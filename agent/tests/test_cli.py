from agent import __main__ as cli


def fake_work(claim_id):
    return f"{claim_id}: decline $0.00 (decided)"


def test_named_claims(client, monkeypatch, capsys):
    monkeypatch.setattr(cli, "work_claim", fake_work)
    cli.main(["CLM-1001", "CLM-1002"])
    assert capsys.readouterr().out == (
        "CLM-1001: working\nCLM-1001: decline $0.00 (decided)\n"
        "CLM-1002: working\nCLM-1002: decline $0.00 (decided)\n"
    )


def test_a_queue_run_capped_at_every_undecided_claim(client, monkeypatch, capsys):
    caps = []
    monkeypatch.setattr(
        cli, "run_queue", lambda cap, thread_id: caps.append(cap) or "All done."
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
    cli.main([])
    assert caps == [24]
    assert capsys.readouterr().out == "\nAll done.\n"


def test_a_queue_run_with_a_cap(client, monkeypatch):
    caps = []
    monkeypatch.setattr(
        cli, "run_queue", lambda cap, thread_id: caps.append(cap) or "Done."
    )
    cli.main(["--cap", "5"])
    assert caps == [5]


def test_nothing_waiting(client, monkeypatch, capsys):
    monkeypatch.setattr(cli, "undecided_claims", list)
    cli.main([])
    assert capsys.readouterr().out == "No claims are waiting.\n"
