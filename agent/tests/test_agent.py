import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main
from backend import db

REASON = "The flight was canceled for a crew problem. The costs are covered."


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def stub(*replies):
    return StubModel(messages=iter(replies))


def calls(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": str(number)}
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
    assert main.get_policy_wording.invoke({}).startswith("# UnderCover Travel")


def test_a_tool_returns_errors_as_text(client):
    assert main.get_claim.invoke({"claim_id": "CLM-9999"}) == (
        'Error 404: {"detail":"CLM-9999 was not found"}'
    )


def test_run_approves_and_pays(client):
    model = stub(
        calls(("get_claim", {"claim_id": "CLM-1001"})),
        calls(
            ("get_policy", {"policy_id": "POL-2001"}),
            ("get_claim_history", {"customer_id": "CUS-3001"}),
            ("get_policy_wording", {}),
        ),
        decision("CLM-1001", 420),
        calls(("pay_claim", {"claim_id": "CLM-1001", "amount": 420})),
        AIMessage(content="Approved CLM-1001 for $420.00."),
    )
    assert main.run("CLM-1001", "thread-1", model) == "Approved CLM-1001 for $420.00."
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"]["amount"] == 420.0
    recorded = steps(client, "CLM-1001")
    assert len(recorded) == 13
    assert recorded[0] == "Called get_claim(claim_id=CLM-1001)"
    assert recorded[1].startswith("get_claim returned: {")
    assert recorded[1].endswith("...")
    assert "Called get_policy_wording()" in recorded
    assert recorded[-1] == "Approved CLM-1001 for $420.00."


def test_run_cannot_pay_over_the_limit(client):
    model = stub(
        decision("CLM-1002", 1150),
        calls(("pay_claim", {"claim_id": "CLM-1002", "amount": 1150})),
        AIMessage(content="Approved for $1,150.00, waiting for sign-off."),
    )
    main.run("CLM-1002", "thread-1", model)
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None
    assert "pay_claim returned: Error 409: " in steps(client, "CLM-1002")[3]
    assert "needs a handler's sign-off" in steps(client, "CLM-1002")[3]


def test_run_without_a_decision_refers_the_claim(client):
    assert main.run("CLM-1001", "thread-1", stub(AIMessage(content="Not sure."))) == (
        "Not sure."
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "refer"
    assert claim["decision"]["reason"] == "The agent finished without a decision."
    assert steps(client, "CLM-1001")[-1] == (
        "Referred, because the agent finished without a decision"
    )


def test_run_uses_the_instructions_from_the_backend(client, monkeypatch):
    prompts = []
    create_agent = main.create_agent

    def spy(model, tools, system_prompt):
        prompts.append(system_prompt)
        return create_agent(model, tools=tools, system_prompt=system_prompt)

    monkeypatch.setattr(main, "create_agent", spy)
    main.run("CLM-1001", "thread-1", stub(AIMessage(content="Not sure.")))
    assert prompts == [
        (db.ROOT / "backend" / "instructions.md").read_text(encoding="utf-8")
    ]


def test_run_on_a_decided_claim(client):
    main.run("CLM-1001", "thread-1", stub(AIMessage(content="Not sure.")))
    with pytest.raises(Exception, match="409 Conflict"):
        main.run("CLM-1001", "thread-2", stub(AIMessage(content="Not sure.")))


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.delenv("REASONING_EFFORT", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    assert main.model().reasoning_effort == "low"
    assert main.model().max_retries == 10
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    assert main.model().reasoning_effort is None


def test_reasoning_effort(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-6-luna")
    monkeypatch.setenv("REASONING_EFFORT", "high")
    assert main.model().reasoning_effort == "high"
