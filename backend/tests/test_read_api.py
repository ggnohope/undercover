from typing import get_args

from fastapi.testclient import TestClient

from backend import db, reference
from backend.main import app


def test_list_claims(client):
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "customer_name": "Maya Patel",
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "amount_claimed": 420.0,
        "submitted_on": "2026-06-24",
        "status": "waiting",
        "decision": None,
        "payout": None,
        "failures": 0,
    }
    assert claims[-1]["claim_id"] == "CLM-1025"
    assert {claim["status"] for claim in claims} == {"waiting"}


def test_get_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["amount_claimed"] == 420.0
    assert claim["status"] == "waiting"
    assert claim["customer_name"] == "Maya Patel"
    assert claim["decision"] is None
    assert claim["sign_off"] is None
    assert claim["payment"] is None


def test_security_claim_is_not_in_the_queue(client):
    response = client.get("/api/claims/CLM-1901")
    assert response.status_code == 404
    assert response.json() == {"detail": "CLM-1901 was not found"}


def test_get_policy(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_details"]["trip_delay_max"] == 800.0
    assert policy["plan_details"]["trip_delay_waiting_hours"] == 6
    assert policy["plan_details"]["deductible"] == 50.0
    assert policy["add_on_details"] == []


def test_get_policy_with_add_ons(client):
    policies = db.load("policies.json")
    with_add_on = next(policy for policy in policies if policy["add_ons"])
    policy = client.get(f"/api/policies/{with_add_on['policy_id']}").json()
    assert [add_on["add_on"] for add_on in policy["add_on_details"]] == with_add_on[
        "add_ons"
    ]


def test_get_claim_history(client):
    history = client.get("/api/customers/CUS-3001/claim-history").json()
    assert [claim["claim_id"] for claim in history] == ["CLM-0412"]
    assert "Maya" not in str(history)
    assert "maya.patel@example.com" not in str(history)


def test_unknown_ids(client):
    assert client.get("/api/policies/POL-9999").status_code == 404
    assert client.get("/api/customers/CUS-9999/claim-history").status_code == 404


def test_the_policy_wording_is_read_by_section(client):
    assert client.get("/api/policy-wording").status_code == 404


def test_instructions(client):
    response = client.get("/api/instructions/claim")
    assert response.text == (
        db.ROOT / "backend" / "instructions" / "claim.md"
    ).read_text(encoding="utf-8")
    assert client.get("/api/instructions/unknown").status_code == 422


def test_each_instructions_file_has_a_name():
    files = {path.stem for path in reference.INSTRUCTIONS.glob("*.md")}
    assert files == set(get_args(reference.InstructionsName))


def test_list_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [handler["name"] for handler in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]


def test_startup_seeds_a_missing_database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "new.db"))
    with TestClient(app) as client:
        assert len(client.get("/api/claims").json()) == 25


def test_startup_keeps_an_existing_database(client):
    with db.connect() as database:
        database.execute("UPDATE claims SET status = 'decided'")
    with TestClient(app) as fresh:
        assert fresh.get("/api/claims/CLM-1001").json()["status"] == "decided"
