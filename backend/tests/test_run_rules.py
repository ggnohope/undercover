from concurrent.futures import ThreadPoolExecutor

REASON = "The flight was canceled for a crew problem. The costs are covered."


def new_run(client, cap):
    return client.post("/api/runs", json={"cap": cap}).json()["run_id"]


def start(client, run_id, claim_id):
    return client.post(f"/api/runs/{run_id}/claims/{claim_id}")


def decline(client, claim_id):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": REASON,
            "policy_section": "9. General exclusions",
        },
    )


def missed(client, run_id):
    return client.get(f"/api/runs/{run_id}/missed").json()


def test_a_run_starts_claims_up_to_its_cap(client):
    run_id = new_run(client, 2)
    assert start(client, run_id, "CLM-1001").json() == {
        "claim_id": "CLM-1001",
        "status": "in_progress",
    }
    assert start(client, run_id, "CLM-1002").status_code == 200
    response = start(client, run_id, "CLM-1003")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "The run is capped at 2 claims and has worked CLM-1001, CLM-1002, "
        "so CLM-1003 stays in the queue."
    )
    assert client.get("/api/claims/CLM-1003").json()["status"] == "waiting"


def test_a_run_starts_only_waiting_claims(client):
    run_id = new_run(client, 2)
    start(client, run_id, "CLM-1001")
    decline(client, "CLM-1001")
    response = start(client, run_id, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is decided, so it cannot be started."


def test_a_claim_back_in_the_queue_is_retried_within_the_cap(client):
    run_id = new_run(client, 1)
    start(client, run_id, "CLM-1001")
    client.post("/api/claims/CLM-1001/release", json={"error": "Timed out"})
    assert missed(client, run_id) == ["CLM-1001"]
    assert start(client, run_id, "CLM-1001").status_code == 200


def finish(client, run_id, summary="One claim declined."):
    return client.post(f"/api/runs/{run_id}/finish", json={"summary": summary})


def test_a_run_is_finished_once_it_has_missed_nothing(client):
    run_id = new_run(client, 1)
    response = finish(client, run_id)
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Not finished. These claims are waiting within the cap: CLM-1001. "
        "Work them, then finish."
    )
    start(client, run_id, "CLM-1001")
    decline(client, "CLM-1001")
    run = finish(client, run_id).json()
    assert run["summary"] == "One claim declined."
    assert run["finished_at"]
    assert client.get(f"/api/runs/{run_id}").json() == run
    assert client.get("/api/runs/99").status_code == 404


def test_a_finished_run_starts_nothing_and_is_not_finished_again(client):
    run_id = new_run(client, 1)
    start(client, run_id, "CLM-1001")
    decline(client, "CLM-1001")
    finish(client, run_id)
    response = start(client, run_id, "CLM-1002")
    assert response.status_code == 409
    assert response.json()["detail"] == f"Run {run_id} is finished."
    assert finish(client, run_id, "Again.").status_code == 409


def test_missed_claims(client):
    run_id = new_run(client, 3)
    assert missed(client, run_id) == ["CLM-1001", "CLM-1002", "CLM-1003"]
    start(client, run_id, "CLM-1002")
    decline(client, "CLM-1002")
    assert missed(client, run_id) == ["CLM-1001", "CLM-1003"]
    assert client.get("/api/runs/99/missed").status_code == 404


def test_cap_holds_with_claims_started_at_once(client):
    run_id = new_run(client, 3)
    ids = [f"CLM-10{number:02d}" for number in range(1, 11)]
    with ThreadPoolExecutor(10) as pool:
        codes = list(pool.map(lambda c: start(client, run_id, c).status_code, ids))
    assert sorted(codes) == [200] * 3 + [409] * 7
