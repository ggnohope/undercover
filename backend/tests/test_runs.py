def start_run(client, cap=5):
    return client.post("/api/runs", json={"cap": cap}).json()


def test_create_a_run(client):
    run = start_run(client)
    assert run["cap"] == 5
    assert run["started_at"]
    assert run["finished_at"] is None
    assert run["summary"] is None
    assert run["todos"] == []


def test_a_run_needs_a_cap_of_at_least_one(client):
    assert client.post("/api/runs", json={"cap": 0}).status_code == 422


def test_the_latest_run(client):
    assert client.get("/api/runs/latest").json() is None
    start_run(client)
    second = start_run(client, cap=2)
    assert client.get("/api/runs/latest").json() == second


def plan(client, run_id, *claim_ids):
    return client.put(f"/api/runs/{run_id}/todos", json={"claim_ids": list(claim_ids)})


def todos(client):
    return client.get("/api/runs/latest").json()["todos"]


def test_a_plan_puts_the_claims_on_the_to_do_list(client):
    run_id = start_run(client)["run_id"]
    run = plan(client, run_id, "CLM-1002", "CLM-1001").json()
    assert run["todos"] == [
        {"number": 1, "content": "CLM-1002: baggage, $1,150.00", "status": "to_do"},
        {"number": 2, "content": "CLM-1001: trip delay, $420.00", "status": "to_do"},
    ]


def test_each_item_follows_its_claim(client):
    run_id = start_run(client)["run_id"]
    plan(client, run_id, "CLM-1001", "CLM-1002", "CLM-1003")
    client.post(f"/api/runs/{run_id}/claims/CLM-1001")
    client.post(f"/api/runs/{run_id}/claims/CLM-1002")
    client.post("/api/claims/CLM-1002/finish")
    client.post(f"/api/runs/{run_id}/claims/CLM-1003")
    for error in ["Timed out", "Timed out again"]:
        client.post("/api/claims/CLM-1003/release", json={"error": error})
        client.post(f"/api/runs/{run_id}/claims/CLM-1003")
    assert [todo["status"] for todo in todos(client)] == [
        "in_progress",
        "done",
        "left_for_handler",
    ]


def test_a_plan_is_refused_when_it_breaks_a_rule(client):
    run_id = start_run(client, cap=2)["run_id"]
    client.post("/api/claims/CLM-1003/start")
    refusals = {
        ("CLM-1001", "CLM-1002", "CLM-1004"): (
            "The run is capped at 2 claims, so its plan cannot have 3."
        ),
        ("CLM-1001", "CLM-1001"): "Each claim goes on the plan once.",
        ("CLM-1003",): "CLM-1003 is in progress, so it cannot be planned.",
    }
    for claim_ids, detail in refusals.items():
        response = plan(client, run_id, *claim_ids)
        assert (response.status_code, response.json()["detail"]) == (409, detail)
    assert plan(client, run_id, "CLM-9999").status_code == 404
    assert plan(client, 99, "CLM-1001").status_code == 404
    plan(client, run_id, "CLM-1001")
    assert plan(client, run_id, "CLM-1002").json()["detail"] == (
        f"Run {run_id} already has a plan."
    )
