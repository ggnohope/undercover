from concurrent.futures import ThreadPoolExecutor

import pytest

from backend import claims, db
from backend.claims import TRANSITIONS, ClaimStatus
from backend.errors import Conflict

REASON = "The flight was canceled for a crew problem. The costs are covered."


def put(claim_id, status):
    with db.transaction() as connection:
        connection.execute(
            "UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id)
        )


@pytest.mark.parametrize("source", list(ClaimStatus))
@pytest.mark.parametrize("target", list(ClaimStatus))
def test_every_transition(client, source, target):
    put("CLM-1001", source)
    with db.transaction() as connection:
        if target in TRANSITIONS[source]:
            claims.move(connection, "CLM-1001", source, target, "moved")
            assert claims.status(connection, "CLM-1001") == target
        else:
            with pytest.raises(ValueError, match="cannot move"):
                claims.move(connection, "CLM-1001", source, target, "moved")


def test_a_move_from_the_wrong_status_is_a_conflict(client):
    with db.transaction() as connection, pytest.raises(Conflict) as error:
        claims.move(
            connection,
            "CLM-1001",
            ClaimStatus.IN_PROGRESS,
            ClaimStatus.WAITING,
            "released",
        )
    assert str(error.value) == "CLM-1001 is waiting, so it cannot be released."


def at_once(times, request):
    """Send the same request from several threads at once, and return the status
    codes."""
    with ThreadPoolExecutor(times) as pool:
        return sorted(pool.map(lambda _: request().status_code, range(times)))


def approve(client, claim_id, payout):
    client.post(f"/api/claims/{claim_id}/start")
    client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": "approve",
            "payout": payout,
            "reason": REASON,
            "policy_section": "3. Trip Delay",
        },
    )


def test_a_claim_is_paid_once_however_many_pay_at_once(client):
    approve(client, "CLM-1001", 420)
    codes = at_once(
        8, lambda: client.post("/api/claims/CLM-1001/payment", json={"amount": 420})
    )
    assert codes == [200] + [409] * 7


def test_a_payout_is_signed_off_once_however_many_sign_off_at_once(client):
    approve(client, "CLM-1002", 1150)
    codes = at_once(
        8,
        lambda: client.post(
            "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-01"}
        ),
    )
    assert codes == [200] + [409] * 7


def test_a_claim_is_decided_once_however_many_decide_at_once(client):
    client.post("/api/claims/CLM-1001/start")
    codes = at_once(
        8,
        lambda: client.post(
            "/api/claims/CLM-1001/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reason": REASON,
                "policy_section": "9. General exclusions",
            },
        ),
    )
    assert codes == [200] + [409] * 7
