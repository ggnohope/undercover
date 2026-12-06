import logging
import threading
import time

import pytest
from langchain_core.messages import AIMessage

from agent.tests.stubs import calls, stub
from agent.workflow import decide_claim, outcome, run_queue
from backend import db


@pytest.fixture(autouse=True)
def steps_are_logged(caplog):
    caplog.set_level(logging.INFO, logger="agent")


def claim_agents(api, **scripts):
    """Return the claims worked and a stand-in for the claim agent, which follows
    each claim's script in turn and declines any other claim."""
    worked = []

    def work(claim_id):
        worked.append(claim_id)
        script = scripts.get(claim_id.replace("-", "_"))
        if script:
            return script.pop(0)(claim_id)
        api.record_decision(
            claim_id,
            {
                "decision": "decline",
                "payout": 0,
                "reason": "Not covered. The loss is excluded.",
                "policy_section": "9. General exclusions",
            },
        )
        return outcome(api.finish_claim(claim_id))

    return worked, work


def failing(api):
    """A real claim agent whose model times out."""
    return lambda claim_id: decide_claim(
        api, stub(error=TimeoutError("Request timed out")), claim_id
    )


def work(*claim_ids):
    return calls(*[("work_claim", {"claim_id": claim_id}) for claim_id in claim_ids])


def finish(summary="All done."):
    return calls(("finish_run", {"summary": summary}))


def statuses(client):
    claims = client.get("/api/claims").json()
    return {
        status: [c["claim_id"] for c in claims if c["status"] == status]
        for status in {c["status"] for c in claims}
    }


def latest_run(client):
    return client.get("/api/runs/latest").json()


def test_the_to_do_list_is_kept(api, client):
    _, worker = claim_agents(api)
    todos = [{"content": f"CLM-100{n}", "status": "to_do"} for n in range(1, 4)]
    coordinator = stub(
        calls(("write_todos", {"todos": todos})),
        calls(("update_todo", {"number": 1, "status": "in_progress"})),
        work("CLM-1001", "CLM-1002", "CLM-1003"),
        calls(*[("update_todo", {"number": n, "status": "done"}) for n in (1, 2, 3)]),
        finish("Three claims declined."),
        AIMessage(content="The run is finished."),
    )
    assert run_queue(api, coordinator, 3, worker) == "Three claims declined."
    run = latest_run(client)
    assert run["cap"] == 3
    assert [todo["content"] for todo in run["todos"]] == [
        "CLM-1001",
        "CLM-1002",
        "CLM-1003",
    ]
    assert {todo["status"] for todo in run["todos"]} == {"done"}


def test_the_queue_agent_sees_the_waiting_claims(api, caplog):
    _, worker = claim_agents(api)
    coordinator = stub(
        calls(("list_waiting_claims", {})),
        work("CLM-1001"),
        finish(),
        AIMessage(content="Done."),
    )
    run_queue(api, coordinator, 1, worker)
    assert 'list_waiting_claims returned: [{"claim_id": "CLM-1001"' in caplog.text
    assert coordinator.seen[0][0].content == (
        db.ROOT / "backend" / "instructions" / "queue.md"
    ).read_text(encoding="utf-8")


def test_a_backend_refusal_is_returned_as_text(api, caplog):
    _, worker = claim_agents(api)
    coordinator = stub(
        calls(("update_todo", {"number": 9, "status": "done"})),
        work("CLM-1001"),
        finish(),
        AIMessage(content="Done."),
    )
    run_queue(api, coordinator, 1, worker)
    assert "update_todo returned: Error 404: Item 9 of run 1 was not found" in (
        caplog.text
    )


def test_the_cap(api, client, caplog):
    worked, worker = claim_agents(api)
    coordinator = stub(
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        finish(),
        AIMessage(content="Done."),
    )
    run_queue(api, coordinator, 2, worker)
    assert worked == ["CLM-1001", "CLM-1002"]
    assert "The run is capped at 2 claims and has worked CLM-1001, CLM-1002" in (
        caplog.text
    )
    assert statuses(client)["waiting"][0] == "CLM-1003"


def test_a_failed_claim_does_not_stop_the_run_and_is_tried_again(api, client, caplog):
    worked, worker = claim_agents(api, CLM_1002=[failing(api)])
    coordinator = stub(
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        work("CLM-1002"),
        finish(),
        AIMessage(content="Done."),
    )
    run_queue(api, coordinator, 3, worker)
    assert worked == ["CLM-1001", "CLM-1002", "CLM-1003", "CLM-1002"]
    assert "CLM-1002: failed (TimeoutError: Request timed out), back in the queue" in (
        caplog.text
    )
    claim = client.get("/api/claims/CLM-1002").json()
    assert (claim["status"], claim["failures"]) == ("decided", 1)
    assert latest_run(client)["summary"] == "All done."


def test_a_claim_that_fails_twice_is_left_for_a_handler(api, client, caplog):
    _, worker = claim_agents(api, CLM_1001=[failing(api), failing(api)])
    coordinator = stub(
        work("CLM-1001"), work("CLM-1001"), finish(), AIMessage(content="Done.")
    )
    run_queue(api, coordinator, 1, worker)
    assert "CLM-1001: failed twice (TimeoutError: Request timed out), referred" in (
        caplog.text
    )
    assert client.get("/api/claims/CLM-1001").json()["decision"]["decision"] == (
        "refer"
    )


def test_no_claim_is_worked_twice(api, client, caplog):
    worked, worker = claim_agents(api)
    coordinator = stub(
        work("CLM-1001"),
        work("CLM-1001"),
        work("CLM-1002"),
        finish(),
        AIMessage(content="Done."),
    )
    run_queue(api, coordinator, 2, worker)
    assert worked == ["CLM-1001", "CLM-1002"]
    assert "Error 409: CLM-1001 is decided, so it cannot be started." in caplog.text


def test_finishing_is_refused_while_a_claim_is_missed(api, client, caplog):
    _, worker = claim_agents(api)
    coordinator = stub(
        work("CLM-1001"),
        finish(),
        work("CLM-1002", "CLM-1003"),
        finish("Three claims declined."),
        AIMessage(content="Done."),
    )
    run_queue(api, coordinator, 3, worker)
    assert (
        "Not finished. These claims are waiting within the cap: CLM-1002, CLM-1003."
    ) in caplog.text
    assert latest_run(client)["summary"] == "Three claims declined."
    assert statuses(client)["waiting"][0] == "CLM-1004"


def test_the_harness_finishes_a_run_the_queue_agent_left(api, client):
    worked, worker = claim_agents(api)
    coordinator = stub(work("CLM-1001"), AIMessage(content="I am done."))
    assert run_queue(api, coordinator, 3, worker) == (
        "The queue agent stopped before finishing the run. The harness worked the "
        "claims it missed: CLM-1002: decline $0.00 (decided); "
        "CLM-1003: decline $0.00 (decided)."
    )
    assert worked == ["CLM-1001", "CLM-1002", "CLM-1003"]
    assert latest_run(client)["finished_at"]
    assert "in_progress" not in statuses(client)


def test_the_harness_retries_a_claim_that_fails_in_its_own_pass(api, client):
    worked, worker = claim_agents(api, CLM_1001=[failing(api)])
    run_queue(api, stub(AIMessage(content="I am done.")), 1, worker)
    assert worked == ["CLM-1001", "CLM-1001"]
    assert latest_run(client)["finished_at"]


def test_the_harness_finishes_a_run_when_the_queue_agent_fails(api, client):
    _, worker = claim_agents(api)
    coordinator = stub(work("CLM-1001"), error=ConnectionError("Provider error"))
    assert run_queue(api, coordinator, 1, worker) == (
        "The queue agent stopped before finishing the run (ConnectionError: "
        "Provider error). No claim within the cap was missed."
    )
    assert statuses(client)["decided"] == ["CLM-1001"]


def test_a_claim_left_in_progress_by_a_stopped_run_is_released(api, client, caplog):
    _, worker = claim_agents(api)
    client.post("/api/claims/CLM-1005/start")
    run_queue(api, stub(work("CLM-1001"), finish(), AIMessage("")), 1, worker)
    assert "CLM-1005: left in progress by a stopped run, now waiting" in caplog.text
    claim = client.get("/api/claims/CLM-1005").json()
    assert (claim["status"], claim["failures"]) == ("waiting", 1)


def test_claims_handed_out_together_are_worked_one_at_a_time(api, client):
    active = []
    most = []
    lock = threading.Lock()
    _, decline = claim_agents(api)

    def slow(claim_id):
        with lock:
            active.append(claim_id)
            most.append(len(active))
        time.sleep(0.02)
        with lock:
            active.remove(claim_id)
        return decline(claim_id)

    coordinator = stub(
        work(*[f"CLM-100{number}" for number in range(1, 6)]),
        finish(),
        AIMessage(content="Done."),
    )
    run_queue(api, coordinator, 5, slow)
    assert max(most) == 1
    assert len(statuses(client)["decided"]) == 5
