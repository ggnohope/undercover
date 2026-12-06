import itertools

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main
from backend import db

REASON = "The flight was canceled for a crew problem. The costs are covered."


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def stub(*replies, error=None):
    def script():
        yield from replies
        if error:
            raise error

    return StubModel(messages=script())


def calls(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"{name}-{number}"}
            for number, (name, args) in enumerate(tool_calls)
        ],
    )


def decision(claim_id, payout):
    return calls(
        (
            "record_decision",
            {
                "claim_id": claim_id,
                "decision": "approve",
                "payout": payout,
                "reason": REASON,
                "policy_section": "3. Trip Delay",
            },
        )
    )


def steps(client, claim_id):
    return [step["text"] for step in client.get(f"/api/claims/{claim_id}/steps").json()]


def test_read_tools(client):
    assert "My flight home from Rome" in main.get_claim.invoke({"claim_id": "CLM-1001"})
    assert '"plan":"premium"' in main.get_policy.invoke({"policy_id": "POL-2001"})
    assert "CLM-0412" in main.get_claim_history.invoke({"customer_id": "CUS-3001"})
    assert "Interpretation notes" in main.list_sections.invoke(
        {"document": "claims_manual"}
    )
    assert "Monkeys" in main.search_documents.invoke({"query": "wild animals"})
    assert main.read_section.invoke(
        {"document": "policy_wording", "number": 3}
    ).startswith("## 3. Trip Delay")


def test_a_tool_returns_errors_as_text(client):
    assert main.get_claim.invoke({"claim_id": "CLM-9999"}) == (
        'Error 404: {"detail":"CLM-9999 was not found"}'
    )


def test_run_claim_reads_decides_and_pays(client):
    model = stub(
        calls(("get_claim", {"claim_id": "CLM-1001"})),
        calls(
            ("get_policy", {"policy_id": "POL-2001"}),
            ("get_claim_history", {"customer_id": "CUS-3001"}),
            ("search_documents", {"query": "meals without receipts"}),
        ),
        calls(
            ("read_section", {"document": "policy_wording", "number": 3}),
            ("read_section", {"document": "claims_manual", "number": 10}),
            ("read_section", {"document": "claims_manual", "number": 99}),
        ),
        decision("CLM-1001", 420),
        calls(("pay_claim", {"claim_id": "CLM-1001", "amount": 420})),
        AIMessage(content="CLM-1001: approve $420.00."),
    )
    assert main.run_claim("CLM-1001", "thread-1", model) == (
        "CLM-1001: approve $420.00 (decided)"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    # The reads run in parallel, so they are recorded in the order they finish.
    assert {(read["document"], read["number"]) for read in claim["sections_read"]} == {
        ("policy_wording", "3"),
        ("claims_manual", "10"),
    }
    recorded = steps(client, "CLM-1001")
    assert recorded[0] == "Called get_claim(claim_id=CLM-1001)"
    assert recorded[1].startswith("get_claim returned: {")
    assert recorded[1].endswith("...")
    assert "Called read_section(document=claims_manual, number=10)" in recorded
    assert recorded[-1] == "CLM-1001: approve $420.00."


def test_run_claim_cannot_pay_over_the_limit(client):
    model = stub(
        decision("CLM-1002", 1150),
        calls(("pay_claim", {"claim_id": "CLM-1002", "amount": 1150})),
        AIMessage(content="Approved for $1,150.00, waiting for sign-off."),
    )
    assert main.run_claim("CLM-1002", "thread-1", model) == (
        "CLM-1002: approve $1,150.00 (awaiting_sign_off)"
    )
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["payment"] is None
    assert "needs a handler's sign-off" in steps(client, "CLM-1002")[3]


def test_run_claim_without_a_decision_refers_the_claim(client):
    assert main.run_claim("CLM-1001", "thread-1", stub(AIMessage("Not sure."))) == (
        "CLM-1001: refer $0.00 (decided)"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["decision"]["reason"] == "The agent finished without a decision."
    assert steps(client, "CLM-1001")[-1] == (
        "Referred, because the agent finished without a decision"
    )


def test_run_claim_uses_the_claim_instructions(client, monkeypatch):
    prompts = []
    create_agent = main.create_agent

    def spy(model, tools, system_prompt):
        prompts.append(system_prompt)
        return create_agent(model, tools=tools, system_prompt=system_prompt)

    monkeypatch.setattr(main, "create_agent", spy)
    main.run_claim("CLM-1001", "thread-1", stub(AIMessage(content="Not sure.")))
    assert prompts == [
        (db.ROOT / "backend" / "instructions" / "claim.md").read_text(encoding="utf-8")
    ]


def test_a_failed_claim_goes_back_in_the_queue(client):
    line = main.work_claim(
        "CLM-1001",
        stub(
            calls(("get_claim", {"claim_id": "CLM-1001"})),
            error=TimeoutError("Request timed out"),
        ),
    )
    assert line == (
        "CLM-1001: failed (TimeoutError: Request timed out), back in the queue"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 1
    assert steps(client, "CLM-1001")[-1] == (
        "Failed: TimeoutError: Request timed out. Back in the queue."
    )


def test_a_claim_that_fails_twice_is_left_for_a_handler(client):
    main.work_claim("CLM-1001", stub(error=TimeoutError("Request timed out")))
    line = main.work_claim("CLM-1001", stub(error=ConnectionError("Provider error")))
    assert line == (
        "CLM-1001: failed twice (ConnectionError: Provider error), "
        "referred for a handler"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "refer"


def test_a_claim_that_fails_after_its_decision_keeps_it_and_is_paid_once(client):
    line = main.work_claim(
        "CLM-1001",
        stub(decision("CLM-1001", 420), error=TimeoutError("Request timed out")),
    )
    assert line == (
        "CLM-1001: approve $420.00 (decided), then failed "
        "(TimeoutError: Request timed out)"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["failures"] == 0
    assert claim["payment"]["amount"] == 420.0


def test_a_claim_agent_that_loops_has_failed(client):
    endless = (
        calls(("get_claim", {"claim_id": "CLM-1001"})) for _ in itertools.count()
    )
    line = main.work_claim("CLM-1001", StubModel(messages=endless))
    assert line.startswith("CLM-1001: failed (GraphRecursionError: ")
    assert line.endswith("back in the queue")


def test_a_claim_that_fails_before_it_starts(client, monkeypatch):
    def broken(*args):
        raise RuntimeError("No route to the model")

    monkeypatch.setattr(main, "run_claim", broken)
    assert main.work_claim("CLM-1001") == (
        "CLM-1001: failed before it started (RuntimeError: No route to the model)"
    )


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.delenv("REASONING_EFFORT", raising=False)
    assert main.model().model_name == "deepseek/deepseek-v4.1-flash"
    assert main.model().reasoning_effort == "low"
    assert main.model().request_timeout == 120
    assert main.model().max_retries == 10
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    assert main.model().reasoning_effort is None


def test_reasoning_effort(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-6-luna")
    monkeypatch.setenv("REASONING_EFFORT", "high")
    assert main.model().reasoning_effort == "high"
