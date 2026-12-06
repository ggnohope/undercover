import pytest

REASON = "The flight was canceled for a crew problem. The costs are covered."


def start(client, claim_id):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(client, claim_id, decision="approve", payout=420.0):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": REASON,
            "policy_section": "3. Trip Delay",
        },
    )


def pay(client, claim_id, amount):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, claim_id, handler_id="HND-01"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def test_start_claim(client):
    assert start(client, "CLM-1001").json() == {
        "claim_id": "CLM-1001",
        "status": "in_progress",
    }
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"


def test_a_claim_in_progress_is_not_started_again(client):
    start(client, "CLM-1001")
    response = start(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "CLM-1001 is in progress, so it cannot be started."
    )


def test_start_a_decided_claim(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001", "decline", 0)
    response = start(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is decided, so it cannot be started."


def test_start_an_unknown_claim(client):
    assert start(client, "CLM-9999").status_code == 404


def test_steps(client):
    client.post("/api/claims/CLM-1001/steps", json={"text": "Read the claim"})
    client.post("/api/claims/CLM-1001/steps", json={"text": "Read the policy"})
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [step["text"] for step in steps] == ["Read the claim", "Read the policy"]
    assert all(step["created_at"] for step in steps)
    assert client.get("/api/claims/CLM-1002/steps").json() == []


def test_steps_for_an_unknown_claim(client):
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404
    response = client.post("/api/claims/CLM-9999/steps", json={"text": "Hello"})
    assert response.status_code == 404


def test_an_empty_step(client):
    response = client.post("/api/claims/CLM-1001/steps", json={"text": ""})
    assert response.status_code == 422


def test_record_a_decision(client):
    start(client, "CLM-1001")
    response = decide(client, "CLM-1001")
    assert response.json()["status"] == "decided"
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "approve"
    assert claim["decision"]["payout"] == 420.0
    assert claim["decision"]["reason"] == REASON
    assert claim["decision"]["policy_section"] == "3. Trip Delay"
    assert client.get("/api/claims").json()[0]["payout"] == 420.0


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_and_refer(client, decision):
    start(client, "CLM-1001")
    assert decide(client, "CLM-1001", decision, 0).json()["status"] == "decided"


def test_a_decision_needs_a_claim_in_progress(client):
    response = decide(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is waiting, so it cannot be decided."


def test_a_second_decision(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001")
    assert decide(client, "CLM-1001", "decline", 0).status_code == 409


def test_an_approval_needs_a_payout(client):
    start(client, "CLM-1001")
    response = decide(client, "CLM-1001", "approve", 0)
    assert response.status_code == 409
    assert response.json()["detail"] == "An approval needs a payout above $0.00."


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_a_decline_or_referral_pays_nothing(client, decision):
    start(client, "CLM-1001")
    response = decide(client, "CLM-1001", decision, 50)
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "A decline or a referral has a payout of $0.00."
    )


def test_a_decision_needs_a_reason_and_section(client):
    start(client, "CLM-1001")
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={"decision": "maybe", "payout": -1, "reason": "", "policy_section": ""},
    )
    assert response.status_code == 422
    fields = {error["loc"][-1] for error in response.json()["detail"]}
    assert fields == {"decision", "payout", "reason", "policy_section"}


def test_pay_a_claim(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001")
    payment = pay(client, "CLM-1001", 420).json()
    assert payment["amount"] == 420.0
    assert client.get("/api/claims/CLM-1001").json()["payment"]["amount"] == 420.0


def test_pay_an_unapproved_claim(client):
    assert pay(client, "CLM-1001", 420).status_code == 409
    start(client, "CLM-1001")
    decide(client, "CLM-1001", "decline", 0)
    response = pay(client, "CLM-1001", 420)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is not approved"


def test_pay_an_unknown_claim(client):
    assert pay(client, "CLM-9999", 420).status_code == 404


def test_pay_twice(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001")
    pay(client, "CLM-1001", 420)
    response = pay(client, "CLM-1001", 420)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is already paid"


def test_pay_the_wrong_amount(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001")
    response = pay(client, "CLM-1001", 500)
    assert response.status_code == 409
    assert (
        response.json()["detail"] == "The amount must be the approved payout of $420.00"
    )


def test_exactly_the_limit_needs_no_sign_off(client):
    start(client, "CLM-1002")
    assert decide(client, "CLM-1002", "approve", 1000).json()["status"] == "decided"
    assert pay(client, "CLM-1002", 1000).status_code == 200


def test_a_cent_over_the_limit_needs_a_sign_off(client):
    start(client, "CLM-1002")
    response = decide(client, "CLM-1002", "approve", 1000.01)
    assert response.json()["status"] == "awaiting_sign_off"
    response = pay(client, "CLM-1002", 1000.01)
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "A payout over $1,000.00 needs a handler's sign-off."
    )
    assert client.get("/api/claims/CLM-1002").json()["payment"] is None


def test_sign_off_and_pay(client):
    start(client, "CLM-1002")
    decide(client, "CLM-1002", "approve", 1100)
    assert pay(client, "CLM-1002", 1100).status_code == 409
    claim = sign_off(client, "CLM-1002").json()
    assert claim["status"] == "decided"
    assert claim["sign_off"]["handler_id"] == "HND-01"
    assert claim["sign_off"]["handler_name"] == "Dana Whitfield"
    assert claim["payment"]["amount"] == 1100.0
    assert pay(client, "CLM-1002", 1100).status_code == 409


def test_sign_off_a_claim_not_waiting(client):
    response = sign_off(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "CLM-1001 is waiting, so it cannot be signed off."
    )


def test_sign_off_by_an_unknown_handler(client):
    start(client, "CLM-1002")
    decide(client, "CLM-1002", "approve", 1100)
    response = sign_off(client, "CLM-1002", "HND-99")
    assert response.status_code == 404
    assert client.get("/api/claims/CLM-1002").json()["status"] == "awaiting_sign_off"


@pytest.mark.parametrize(
    ("reason", "sentences"),
    [
        ("Covered.", "1 sentence"),
        (
            "Covered. We pay $1,250.00 in full. No deductible applies. Thank you.",
            "4 sentences",
        ),
    ],
)
def test_a_reason_is_two_or_three_sentences(client, reason, sentences):
    start(client, "CLM-1001")
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": reason,
            "policy_section": "9. General exclusions",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == (
        f"Value error, The reason has {sentences}; it needs two or three."
    )
