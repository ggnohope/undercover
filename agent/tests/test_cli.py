from agent import __main__ as cli


def fake_work(claim_id):
    return f"{claim_id}: decline $0.00 (decided)"


def test_one_claim(client, monkeypatch, capsys):
    monkeypatch.setattr(cli, "work_claim", fake_work)
    cli.main(["CLM-1001"])
    assert capsys.readouterr().out == (
        "CLM-1001: working\nCLM-1001: decline $0.00 (decided)\n"
    )


def test_every_undecided_claim(client, monkeypatch):
    ran = []
    monkeypatch.setattr(
        cli, "work_claim", lambda claim_id: ran.append(claim_id) or fake_work(claim_id)
    )
    client.post("/api/claims/CLM-1001/start")
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered.",
            "policy_section": "9. General exclusions",
        },
    )
    client.post("/api/claims/CLM-1002/start")
    cli.main([])
    assert ran == [f"CLM-{number}" for number in range(1002, 1026)]
