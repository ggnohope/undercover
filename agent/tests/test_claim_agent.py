import itertools

from langchain_core.messages import AIMessage

from agent.tests.stubs import StubModel, calls, stub
from agent.workflow import work_claims
from backend import db

REASON = "The flight was canceled for a crew problem. The costs are covered."


def approve(payout):
    return calls(
        (
            "record_decision",
            {
                "decision": "approve",
                "payout": payout,
                "reason": REASON,
                "policy_section": "3. Trip Delay",
            },
        )
    )


def work(api, claim_id, model):
    return work_claims(api, model, [claim_id])[0]


def steps(client, claim_id):
    return [step["text"] for step in client.get(f"/api/claims/{claim_id}/steps").json()]


def test_a_claim_agent_reads_decides_and_pays(api, client):
    model = stub(
        calls(("get_claim", {})),
        calls(
            ("get_policy", {"policy_id": "POL-2001"}),
            ("get_claim_history", {"customer_id": "CUS-3001"}),
            ("list_sections", {"document": "claims_manual"}),
            ("search_documents", {"query": "meals without receipts"}),
        ),
        calls(
            ("read_section", {"document": "policy_wording", "number": 3}),
            ("read_section", {"document": "claims_manual", "number": 10}),
            ("read_section", {"document": "claims_manual", "number": 99}),
        ),
        approve(420),
        calls(("pay_claim", {"amount": 420})),
        AIMessage(content="CLM-1001: approve $420.00."),
    )
    assert work(api, "CLM-1001", model) == "CLM-1001: approve $420.00 (decided)"
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["payment"]["amount"] == 420
    # The reads run in parallel, so they are recorded in the order they finish.
    assert {(read["document"], read["number"]) for read in claim["sections_read"]} == {
        ("policy_wording", "3"),
        ("claims_manual", "10"),
    }
    recorded = steps(client, "CLM-1001")
    assert recorded[0] == "Called get_claim()"
    assert recorded[1].startswith('get_claim returned: {"claim_id": "CLM-1001"')
    assert recorded[1].endswith("...")
    assert any('"plan": "premium"' in step for step in recorded)
    assert "Called list_sections(document=claims_manual)" in recorded
    assert "read_section returned: Error 404: Section 99 of claims_manual was " in (
        "\n".join(recorded)
    )
    assert recorded[-1] == "CLM-1001: approve $420.00."


def test_a_claim_agent_uses_the_claim_instructions(api):
    model = stub(AIMessage(content="Not sure."))
    work(api, "CLM-1001", model)
    assert model.seen[0][0].content == (
        db.ROOT / "backend" / "instructions" / "claim.md"
    ).read_text(encoding="utf-8")


def test_a_claim_agent_cannot_pay_over_the_limit(api, client):
    model = stub(
        approve(1150),
        calls(("pay_claim", {"amount": 1150})),
        AIMessage(content="Approved, waiting for sign-off."),
    )
    assert work(api, "CLM-1002", model) == (
        "CLM-1002: approve $1,150.00 (awaiting_sign_off)"
    )
    assert client.get("/api/claims/CLM-1002").json()["payment"] is None
    assert "needs a handler's sign-off" in steps(client, "CLM-1002")[3]


def test_a_claim_left_without_a_decision_is_referred(api, client):
    assert work(api, "CLM-1001", stub(AIMessage("Not sure."))) == (
        "CLM-1001: refer $0.00 (decided)"
    )
    assert client.get("/api/claims/CLM-1001").json()["decision"]["reason"] == (
        "The agent finished without a decision."
    )


def test_a_failed_claim_goes_back_in_the_queue(api, client):
    model = stub(calls(("get_claim", {})), error=TimeoutError("Request timed out"))
    assert work(api, "CLM-1001", model) == (
        "CLM-1001: failed (TimeoutError: Request timed out), back in the queue"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 1


def test_a_claim_that_fails_twice_is_left_for_a_handler(api, client):
    work(api, "CLM-1001", stub(error=TimeoutError("Request timed out")))
    assert work(api, "CLM-1001", stub(error=ConnectionError("Provider error"))) == (
        "CLM-1001: failed twice (ConnectionError: Provider error), "
        "referred for a handler"
    )
    assert client.get("/api/claims/CLM-1001").json()["decision"]["decision"] == (
        "refer"
    )


def test_a_claim_that_fails_after_its_decision_keeps_it_and_is_paid(api, client):
    model = stub(approve(420), error=TimeoutError("Request timed out"))
    assert work(api, "CLM-1001", model) == (
        "CLM-1001: approve $420.00 (decided), then failed "
        "(TimeoutError: Request timed out)"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["failures"] == 0
    assert claim["payment"]["amount"] == 420


def test_a_claim_agent_that_loops_has_failed(api):
    endless = (calls(("get_claim", {})) for _ in itertools.count())
    line = work(api, "CLM-1001", StubModel(messages=endless))
    assert line.startswith("CLM-1001: failed (GraphRecursionError: ")
    assert line.endswith("back in the queue")


def test_a_claim_that_cannot_start_is_not_worked(api):
    work(api, "CLM-1001", stub(AIMessage("Not sure.")))
    assert work(api, "CLM-1001", stub()) == (
        "CLM-1001: not started (CLM-1001 is decided, so it cannot be started.)"
    )


def test_a_tool_error_that_is_not_the_backend_stops_the_agent(api):
    model = stub(calls(("read_section", {"document": "claims_manual", "number": "x"})))
    line = work(api, "CLM-1001", model)
    assert line.startswith("CLM-1001: failed (")
