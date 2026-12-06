"""What the API shows of claims, policies and customers: read-only views put
together from the store, the reference data and the documents."""

import json
from typing import Any

from backend import documents, reference, store
from backend.claims import status
from backend.errors import NotFound
from backend.money import from_cents
from backend.store import Connection, Row


def queue(connection: Connection) -> list[dict[str, Any]]:
    """Return every claim in the queue with its status and decision."""
    claims = []
    for row in store.queue(connection):
        data = json.loads(row["data"])
        claims.append(
            {
                "claim_id": data["claim_id"],
                "customer_name": row["name"],
                "claim_type": data["claim_type"],
                "summary": data["summary"],
                "amount_claimed": data["amount_claimed"],
                "submitted_on": data["submitted_on"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": None
                if row["payout_cents"] is None
                else from_cents(row["payout_cents"]),
                "failures": row["failures"],
            }
        )
    return claims


def decision_record(row: Row) -> dict[str, Any]:
    return {
        "decision": row["decision"],
        "payout": from_cents(row["payout_cents"]),
        "reason": row["reason"],
        "policy_section": row["policy_section"],
        "decided_at": row["decided_at"],
    }


def claim(connection: Connection, claim_id: str) -> dict[str, Any]:
    """Return one claim in full, with its status, decision, sign-off, payment and
    the sections the agent read."""
    row = store.claim(connection, claim_id)
    if row is None:
        raise NotFound(f"{claim_id} was not found")
    decision = store.decision(connection, claim_id)
    signed = store.sign_off(connection, claim_id)
    payment = store.payment(connection, claim_id)
    return {
        **json.loads(row["data"]),
        "status": row["status"],
        "failures": row["failures"],
        "customer_name": row["name"],
        "decision": decision_record(decision) if decision else None,
        "sign_off": {
            **dict(signed),
            "handler_name": reference.handlers()[signed["handler_id"]]["name"],
        }
        if signed
        else None,
        "payment": {
            "amount": from_cents(payment["amount_cents"]),
            "paid_at": payment["paid_at"],
        }
        if payment
        else None,
        "sections_read": [
            {
                **dict(read),
                "title": documents.section(read["document"], read["number"])["title"],
            }
            for read in store.reads(connection, claim_id)
        ],
    }


def steps(connection: Connection, claim_id: str) -> list[dict[str, Any]]:
    status(connection, claim_id)
    return [dict(row) for row in store.steps(connection, claim_id)]


def policy(connection: Connection, policy_id: str) -> dict[str, Any]:
    """Return a policy with its plan's limits and its add-ons' details."""
    row = store.policy(connection, policy_id)
    if row is None:
        raise NotFound(f"{policy_id} was not found")
    data = json.loads(row["data"])
    return {
        **data,
        "plan_details": reference.plans()[data["plan"]],
        "add_on_details": [reference.add_ons()[add_on] for add_on in data["add_ons"]],
    }


def claim_history(connection: Connection, customer_id: str) -> list[dict[str, Any]]:
    """Return a customer's earlier claims, without their contact details."""
    row = store.customer(connection, customer_id)
    if row is None:
        raise NotFound(f"{customer_id} was not found")
    return json.loads(row["data"])["previous_claims"]
