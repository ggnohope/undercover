from agent import __main__ as cli
from agent import main


def fake_run(claim_id, thread_id):
    main.request("POST", f"/api/claims/{claim_id}/start")
    main.request(
        "POST",
        f"/api/claims/{claim_id}/decision",
        {
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered.",
            "policy_section": "9. General exclusions",
        },
    )
    return "Declined."


def test_one_claim(client, monkeypatch, capsys):
    monkeypatch.setattr(cli, "run", fake_run)
    cli.main(["CLM-1001"])
    assert capsys.readouterr().out == (
        "CLM-1001: working\nCLM-1001: decline $0.00 (decided). Not covered.\n"
    )


def test_every_undecided_claim(client, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(
        cli,
        "run",
        lambda claim_id, thread_id: (
            ran.append(claim_id) or fake_run(claim_id, thread_id)
        ),
    )
    fake_run("CLM-1001", "thread-1")
    main.request("POST", "/api/claims/CLM-1002/start")
    cli.main([])
    assert ran == [f"CLM-{number}" for number in range(1002, 1026)]
    assert "CLM-1025: decline $0.00 (decided)" in capsys.readouterr().out
