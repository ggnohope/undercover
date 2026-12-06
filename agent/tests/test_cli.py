from langchain_core.messages import AIMessage

from agent.__main__ import main
from agent.tests.stubs import calls, stub

DECLINE = calls(
    (
        "record_decision",
        {
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered. The loss is excluded.",
            "policy_section": "9. General exclusions",
        },
    )
)


def decide_all_but(client, *left):
    for claim in client.get("/api/claims").json():
        if claim["claim_id"] not in left:
            client.post(f"/api/claims/{claim['claim_id']}/start")
            client.post(f"/api/claims/{claim['claim_id']}/finish")


def test_named_claims(api, capsys):
    model = stub(DECLINE, AIMessage("Declined."), DECLINE, AIMessage("Declined."))
    main(["CLM-1001", "CLM-1002", "CLM-1001"], api, model)
    assert capsys.readouterr().out == (
        "CLM-1001: decline $0.00 (decided)\n"
        "CLM-1002: decline $0.00 (decided)\n"
        "CLM-1001: not started (CLM-1001 is decided, so it cannot be started.)\n"
    )


def test_a_queue_run_capped_at_every_undecided_claim(api, client, capsys):
    decide_all_but(client, "CLM-1007")
    model = stub(
        calls(("work_claim", {"claim_id": "CLM-1007"})),
        DECLINE,
        AIMessage("Declined."),
        calls(("finish_run", {"summary": "One claim declined."})),
        AIMessage("Done."),
    )
    main([], api, model)
    assert client.get("/api/runs/latest").json()["cap"] == 1
    assert capsys.readouterr().out == "\nOne claim declined.\n"


def test_a_queue_run_with_a_cap(api, client):
    replies = [AIMessage("I stop here.")]
    for _ in range(2):
        replies += [DECLINE, AIMessage("Declined.")]
    main(["--cap", "2"], api, stub(*replies))
    assert client.get("/api/runs/latest").json()["cap"] == 2
    assert len([c for c in client.get("/api/claims").json() if c["decision"]]) == 2


def test_nothing_waiting(api, client, capsys):
    decide_all_but(client)
    main([], api, stub())
    assert capsys.readouterr().out == "No claims are waiting.\n"
