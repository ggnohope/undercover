def steps(client, claim_id):
    return [step["text"] for step in client.get(f"/api/claims/{claim_id}/steps").json()]


def release(client, claim_id, error="Timed out."):
    return client.post(f"/api/claims/{claim_id}/release", json={"error": error})


def test_a_first_failure_puts_the_claim_back_in_the_queue(client):
    client.post("/api/claims/CLM-1001/start")
    claim = release(client, "CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 1
    assert claim["decision"] is None
    assert steps(client, "CLM-1001") == ["Failed: Timed out. Back in the queue."]


def test_a_second_failure_refers_the_claim(client):
    for error in ["Timed out", "Provider error 502"]:
        client.post("/api/claims/CLM-1001/start")
        claim = release(client, "CLM-1001", error).json()
    assert claim["status"] == "decided"
    assert claim["failures"] == 2
    assert claim["decision"]["decision"] == "refer"
    assert claim["decision"]["payout"] == 0
    assert claim["decision"]["reason"] == (
        "The agent failed on this claim twice, most recently with: "
        "Provider error 502. A handler needs to decide it."
    )
    assert steps(client, "CLM-1001")[-1] == "Failed twice. Left for a handler."


def test_only_a_claim_in_progress_is_released(client):
    assert release(client, "CLM-1001").status_code == 409
    client.post("/api/claims/CLM-1001/start")
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered.",
            "policy_section": "9. General exclusions",
        },
    )
    assert release(client, "CLM-1001").status_code == 409
    assert release(client, "CLM-9999").status_code == 404


def test_a_released_claim_is_decided_as_usual(client):
    client.post("/api/claims/CLM-1001/start")
    release(client, "CLM-1001")
    client.post("/api/claims/CLM-1001/start")
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "approve",
            "payout": 420,
            "reason": "Covered.",
            "policy_section": "3. Trip Delay",
        },
    )
    assert response.json()["status"] == "decided"
    assert client.get("/api/claims/CLM-1001").json()["failures"] == 1
