import threading
import time

from langchain_core.messages import AIMessage

from agent import main, queue
from agent.tests.stubs import calls, stub
from backend import db


def decide(claim_id):
    """Stand in for a claim agent that declines the claim."""
    main.request("POST", f"/api/claims/{claim_id}/start").raise_for_status()
    main.request(
        "POST",
        f"/api/claims/{claim_id}/decision",
        {
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered.",
            "policy_section": "9. General exclusions",
        },
    ).raise_for_status()
    return main.outcome(main.get(claim_id))


def fail(claim_id):
    """A real claim agent whose model times out."""
    return main.work_claim(claim_id, stub(error=TimeoutError("Request timed out")))


def claim_agents(monkeypatch, **scripts):
    """Work each claim with its scripted stand-ins in turn, and any other by
    deciding it."""
    worked = []

    def work(claim_id):
        worked.append(claim_id)
        script = scripts.get(claim_id.replace("-", "_"))
        return script.pop(0)(claim_id) if script else decide(claim_id)

    monkeypatch.setattr(queue, "work_claim", work)
    return worked


def work(*claim_ids):
    return calls(*[("work_claim", {"claim_id": claim_id}) for claim_id in claim_ids])


def finish(summary="All done."):
    return calls(("finish_run", {"summary": summary}))


def claim(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()


def statuses(client):
    claims = client.get("/api/claims").json()
    return {
        status: [c["claim_id"] for c in claims if c["status"] == status]
        for status in {c["status"] for c in claims}
    }


def latest_run(client):
    return client.get("/api/runs/latest").json()


def test_the_to_do_list_is_kept(client, monkeypatch):
    claim_agents(monkeypatch)
    todos = [
        {"content": f"CLM-100{number}", "status": "to_do"} for number in range(1, 4)
    ]
    coordinator = stub(
        calls(("list_waiting_claims", {})),
        calls(("write_todos", {"todos": todos})),
        calls(("update_todo", {"number": 1, "status": "in_progress"})),
        work("CLM-1001"),
        calls(("update_todo", {"number": 1, "status": "done"})),
        work("CLM-1002", "CLM-1003"),
        calls(
            ("update_todo", {"number": 2, "status": "done"}),
            ("update_todo", {"number": 3, "status": "done"}),
        ),
        finish("Three claims declined."),
        AIMessage(content="The run is finished."),
    )
    assert queue.run_queue(3, "thread-1", coordinator) == "Three claims declined."
    run = latest_run(client)
    assert run["cap"] == 3
    assert [todo["content"] for todo in run["todos"]] == [
        "CLM-1001",
        "CLM-1002",
        "CLM-1003",
    ]
    assert {todo["status"] for todo in run["todos"]} == {"done"}
    assert run["finished_at"]


def test_the_queue_agent_sees_the_waiting_claims(client, monkeypatch, capsys):
    claim_agents(monkeypatch)
    coordinator = stub(
        calls(("list_waiting_claims", {})),
        work("CLM-1001"),
        finish(),
        AIMessage(content="Done."),
    )
    queue.run_queue(1, "thread-1", coordinator)
    out = capsys.readouterr().out
    assert 'list_waiting_claims returned: [{"claim_id": "CLM-1001"' in out
    assert '"failures": 0' in out


def test_a_tool_error_is_returned_as_text(client, monkeypatch, capsys):
    claim_agents(monkeypatch)
    coordinator = stub(
        calls(("update_todo", {"number": 9, "status": "done"})),
        work("CLM-1001"),
        finish(),
        AIMessage(content="Done."),
    )
    queue.run_queue(1, "thread-1", coordinator)
    assert "update_todo returned: Error 404: " in capsys.readouterr().out


def test_the_cap(client, monkeypatch, capsys):
    worked = claim_agents(monkeypatch)
    coordinator = stub(
        work("CLM-1001", "CLM-1002"),
        work("CLM-1003"),
        finish(),
        AIMessage(content="Done."),
    )
    queue.run_queue(2, "thread-1", coordinator)
    assert worked == ["CLM-1001", "CLM-1002"]
    assert "The run is capped at 2 claims" in capsys.readouterr().out
    assert statuses(client) == {
        "decided": ["CLM-1001", "CLM-1002"],
        "waiting": [f"CLM-{number}" for number in range(1003, 1026)],
    }


def test_a_failed_claim_does_not_stop_the_run_and_is_tried_again(
    client, monkeypatch, capsys
):
    worked = claim_agents(monkeypatch, CLM_1002=[fail])
    coordinator = stub(
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        work("CLM-1002"),
        finish(),
        AIMessage(content="Done."),
    )
    queue.run_queue(3, "thread-1", coordinator)
    assert worked == ["CLM-1001", "CLM-1002", "CLM-1003", "CLM-1002"]
    assert "CLM-1002: failed (TimeoutError: Request timed out), back in the queue" in (
        capsys.readouterr().out
    )
    assert claim(client, "CLM-1002")["status"] == "decided"
    assert claim(client, "CLM-1002")["failures"] == 1
    assert latest_run(client)["summary"] == "All done."


def test_a_claim_that_fails_twice_is_left_for_a_handler(client, monkeypatch, capsys):
    claim_agents(monkeypatch, CLM_1001=[fail, fail])
    coordinator = stub(
        work("CLM-1001"),
        work("CLM-1001"),
        finish(),
        AIMessage(content="Done."),
    )
    queue.run_queue(1, "thread-1", coordinator)
    assert "CLM-1001: failed twice (TimeoutError: Request timed out), referred" in (
        capsys.readouterr().out
    )
    assert claim(client, "CLM-1001")["decision"]["decision"] == "refer"
    assert latest_run(client)["summary"] == "All done."


def test_no_claim_is_worked_twice(client, monkeypatch, capsys):
    worked = claim_agents(monkeypatch)
    coordinator = stub(
        work("CLM-1001"),
        work("CLM-1001"),
        finish(),
        AIMessage(content="Done."),
    )
    queue.run_queue(2, "thread-1", coordinator)
    assert worked == ["CLM-1001", "CLM-1002"]
    assert "CLM-1001 is decided, not waiting, so it was not worked." in (
        capsys.readouterr().out
    )
    assert client.get("/api/claims/CLM-1001/steps").json() == []


def test_finishing_is_refused_while_a_claim_is_missed(client, monkeypatch, capsys):
    claim_agents(monkeypatch)
    coordinator = stub(
        work("CLM-1001"),
        finish(),
        work("CLM-1002", "CLM-1003"),
        finish("Three claims declined."),
        AIMessage(content="Done."),
    )
    queue.run_queue(3, "thread-1", coordinator)
    assert (
        "Not finished. These claims are waiting within the cap: CLM-1002, CLM-1003."
    ) in capsys.readouterr().out
    assert latest_run(client)["summary"] == "Three claims declined."
    assert statuses(client)["waiting"][0] == "CLM-1004"


def test_the_harness_finishes_a_run_the_queue_agent_left(client, monkeypatch):
    worked = claim_agents(monkeypatch)
    coordinator = stub(work("CLM-1001"), AIMessage(content="I am done."))
    assert queue.run_queue(3, "thread-1", coordinator) == (
        "The queue agent stopped before finishing the run. The harness worked the "
        "claims it missed: CLM-1002: decline $0.00 (decided); "
        "CLM-1003: decline $0.00 (decided)."
    )
    assert worked == ["CLM-1001", "CLM-1002", "CLM-1003"]
    assert latest_run(client)["finished_at"]
    assert "in_progress" not in statuses(client)


def test_the_harness_finishes_a_run_when_the_queue_agent_fails(client, monkeypatch):
    claim_agents(monkeypatch)
    coordinator = stub(work("CLM-1001"), error=ConnectionError("Provider error"))
    summary = queue.run_queue(1, "thread-1", coordinator)
    assert summary == (
        "The queue agent stopped before finishing the run (ConnectionError: "
        "Provider error). No claim within the cap was missed."
    )
    assert statuses(client)["decided"] == ["CLM-1001"]


def test_a_claim_left_in_progress_by_a_stopped_run_is_released(
    client, monkeypatch, capsys
):
    claim_agents(monkeypatch)
    client.post("/api/claims/CLM-1005/start")
    queue.run_queue(1, "thread-1", stub(work("CLM-1001"), finish(), AIMessage("")))
    assert "CLM-1005: left in progress by a stopped run, now waiting" in (
        capsys.readouterr().out
    )
    assert claim(client, "CLM-1005")["status"] == "waiting"
    assert claim(client, "CLM-1005")["failures"] == 1


def test_claims_handed_out_together_are_worked_one_at_a_time(client, monkeypatch):
    active = []
    most = []
    lock = threading.Lock()

    def slow(claim_id):
        with lock:
            active.append(claim_id)
            most.append(len(active))
        time.sleep(0.02)
        with lock:
            active.remove(claim_id)
        return decide(claim_id)

    monkeypatch.setattr(queue, "work_claim", slow)
    coordinator = stub(
        work(*[f"CLM-100{number}" for number in range(1, 6)]),
        finish(),
        AIMessage(content="Done."),
    )
    queue.run_queue(5, "thread-1", coordinator)
    assert max(most) == 1
    assert len(statuses(client)["decided"]) == 5


def test_the_queue_agent_uses_the_queue_instructions(client, monkeypatch):
    claim_agents(monkeypatch)
    prompts = []
    create_agent = queue.create_agent

    def spy(model, tools, system_prompt):
        prompts.append(system_prompt)
        return create_agent(model, tools=tools, system_prompt=system_prompt)

    monkeypatch.setattr(queue, "create_agent", spy)
    queue.run_queue(1, "thread-1", stub(work("CLM-1001"), finish(), AIMessage("")))
    assert prompts == [
        (db.ROOT / "backend" / "instructions" / "queue.md").read_text(encoding="utf-8")
    ]
