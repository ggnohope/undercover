from decimal import Decimal

from backend.money import dollars, from_cents, to_cents

REASON = "The flight was canceled for a crew problem. The costs are covered."


def approve(client, claim_id, payout):
    client.post(f"/api/claims/{claim_id}/start")
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": "approve",
            "payout": payout,
            "reason": REASON,
            "policy_section": "3. Trip Delay",
        },
    )


def test_cents_are_exact(client):
    assert approve(client, "CLM-1001", 0.1 + 0.2).status_code == 422
    assert approve(client, "CLM-1001", "0.30").status_code == 200
    paid = client.post("/api/claims/CLM-1001/payment", json={"amount": 0.3})
    assert paid.status_code == 200
    assert paid.json()["amount"] == 0.3
    assert client.get("/api/claims/CLM-1001").json()["payment"]["amount"] == 0.3


def test_a_part_of_a_cent_is_refused(client):
    assert approve(client, "CLM-1001", 420.005).status_code == 422


def test_the_limit_is_compared_exactly(client):
    assert approve(client, "CLM-1001", "1000.00").json()["status"] == "decided"
    assert approve(client, "CLM-1002", "1000.01").json()["status"] == (
        "awaiting_sign_off"
    )


def test_conversions():
    assert to_cents(Decimal("1250.10")) == 125010
    assert from_cents(125010) == Decimal("1250.10")
    assert dollars(from_cents(125010)) == "$1,250.10"
