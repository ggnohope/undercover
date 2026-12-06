REASON = "The flight was canceled for a crew problem. The costs are covered."


def decide(client, claim_id, decision, payout):
    client.post(f"/api/claims/{claim_id}/start")
    client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": REASON,
            "policy_section": "3. Trip Delay",
        },
    )


def finish(client, claim_id):
    return client.post(f"/api/claims/{claim_id}/finish")


def release(client, claim_id, error="Timed out"):
    return client.post(f"/api/claims/{claim_id}/release", json={"error": error})


def steps(client, claim_id):
    return [step["text"] for step in client.get(f"/api/claims/{claim_id}/steps").json()]


def test_a_claim_left_without_a_decision_is_referred(client):
    client.post("/api/claims/CLM-1001/start")
    claim = finish(client, "CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "refer"
    assert claim["decision"]["reason"] == "The agent finished without a decision."
    assert steps(client, "CLM-1001") == ["Referred: the agent left no decision."]


def test_an_approval_left_unpaid_is_paid(client):
    decide(client, "CLM-1001", "approve", 420)
    claim = finish(client, "CLM-1001").json()
    assert claim["payment"]["amount"] == 420
    assert steps(client, "CLM-1001") == ["Paid $420.00, left unpaid."]


def test_a_paid_or_signed_off_claim_is_left_as_it_is(client):
    decide(client, "CLM-1001", "approve", 420)
    client.post("/api/claims/CLM-1001/payment", json={"amount": 420})
    decide(client, "CLM-1002", "approve", 1150)
    finish(client, "CLM-1001")
    claim = finish(client, "CLM-1002").json()
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None
    assert steps(client, "CLM-1001") == []


def test_a_waiting_claim_cannot_be_finished(client):
    response = finish(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is waiting, so it cannot be finished."


def test_a_failure_after_the_decision_keeps_it_and_pays_it(client):
    decide(client, "CLM-1001", "approve", 420)
    released = release(client, "CLM-1001").json()
    assert released["outcome"] == "already_decided"
    claim = released["claim"]
    assert claim["status"] == "decided"
    assert claim["failures"] == 0
    assert claim["payment"]["amount"] == 420
    assert steps(client, "CLM-1001") == [
        "Failed after its decision: Timed out.",
        "Paid $420.00, left unpaid.",
    ]


def test_claims_left_in_progress_by_a_stopped_run_are_released(client):
    client.post("/api/claims/CLM-1001/start")
    client.post("/api/claims/CLM-1002/start")
    client.post("/api/claims/CLM-1002/release", json={"error": "Provider error"})
    client.post("/api/claims/CLM-1002/start")
    released = client.post("/api/claims/release-stopped").json()
    assert released == [
        {"claim_id": "CLM-1001", "status": "waiting"},
        {"claim_id": "CLM-1002", "status": "decided"},
    ]
    assert steps(client, "CLM-1001") == [
        "Failed: The previous run stopped while working on this claim. "
        "Back in the queue."
    ]
