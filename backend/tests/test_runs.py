TODOS = [
    {"content": "Work CLM-1001", "status": "in_progress"},
    {"content": "Work CLM-1002", "status": "to_do"},
]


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


def test_write_todos_replaces_the_list(client):
    run_id = start_run(client)["run_id"]
    client.put(f"/api/runs/{run_id}/todos", json={"todos": TODOS})
    run = client.put(
        f"/api/runs/{run_id}/todos",
        json={"todos": [*TODOS, {"content": "Write the summary", "status": "to_do"}]},
    ).json()
    assert [todo["number"] for todo in run["todos"]] == [1, 2, 3]
    assert run["todos"][0] == {
        "number": 1,
        "content": "Work CLM-1001",
        "status": "in_progress",
    }


def test_update_one_todo(client):
    run_id = start_run(client)["run_id"]
    client.put(f"/api/runs/{run_id}/todos", json={"todos": TODOS})
    client.post(f"/api/runs/{run_id}/todos/1", json={"status": "done"})
    client.post(f"/api/runs/{run_id}/todos/2", json={"status": "left_for_handler"})
    todos = client.get("/api/runs/latest").json()["todos"]
    assert [todo["status"] for todo in todos] == ["done", "left_for_handler"]


def test_unknown_todo_status_or_run(client):
    run_id = start_run(client)["run_id"]
    client.put(f"/api/runs/{run_id}/todos", json={"todos": TODOS})
    assert (
        client.post(f"/api/runs/{run_id}/todos/9", json={"status": "done"}).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/runs/{run_id}/todos/1", json={"status": "skipped"}
        ).status_code
        == 422
    )
    assert client.put("/api/runs/99/todos", json={"todos": TODOS}).status_code == 404


def test_finish_a_run(client):
    run_id = start_run(client)["run_id"]
    run = client.post(
        f"/api/runs/{run_id}/finish", json={"summary": "Five claims decided."}
    ).json()
    assert run["summary"] == "Five claims decided."
    assert run["finished_at"]
    again = client.post(f"/api/runs/{run_id}/finish", json={"summary": "Again."})
    assert again.status_code == 409
