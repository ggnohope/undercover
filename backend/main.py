"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from backend import db

PLANS = {plan["plan"]: plan for plan in db.load("plans.json")["plans"]}
ADD_ONS = {add_on["add_on"]: add_on for add_on in db.load("plans.json")["add_ons"]}
HANDLERS = {handler["handler_id"]: handler for handler in db.load("handlers.json")}
POLICY_WORDING = (db.DATA / "policy_wording.md").read_text(encoding="utf-8")
INSTRUCTIONS = Path(__file__).parent / "instructions.md"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not db.path().exists():
        db.reset()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def find(database: sqlite3.Connection, sql: str, key: str) -> sqlite3.Row:
    """Return the one row for key, or raise 404."""
    row = database.execute(sql, (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"{key} was not found")
    return row


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List the claims queue with each claim's status and decision."""
    with db.connect() as database:
        rows = database.execute(
            """SELECT c.data, c.status, cu.name, d.decision, d.payout
            FROM claims c
            JOIN customers cu USING (customer_id)
            LEFT JOIN decisions d USING (claim_id)
            ORDER BY c.claim_id"""
        ).fetchall()
    claims = []
    for row in rows:
        claim = json.loads(row["data"])
        claims.append(
            {
                "claim_id": claim["claim_id"],
                "customer_name": row["name"],
                "claim_type": claim["claim_type"],
                "summary": claim["summary"],
                "amount_claimed": claim["amount_claimed"],
                "submitted_on": claim["submitted_on"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": row["payout"],
            }
        )
    return claims


def claim_record(database: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Return one claim in full, with its status, decision, sign-off and payment."""
    row = find(
        database,
        """SELECT c.data, c.status, cu.name FROM claims c
        JOIN customers cu USING (customer_id) WHERE claim_id = ?""",
        claim_id,
    )
    decision = database.execute(
        """SELECT decision, payout, reason, policy_section, decided_at
        FROM decisions WHERE claim_id = ?""",
        (claim_id,),
    ).fetchone()
    sign_off = database.execute(
        "SELECT handler_id, signed_off_at FROM sign_offs WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    payment = database.execute(
        "SELECT amount, paid_at FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return {
        **json.loads(row["data"]),
        "status": row["status"],
        "customer_name": row["name"],
        "decision": dict(decision) if decision else None,
        "sign_off": {
            **dict(sign_off),
            "handler_name": HANDLERS[sign_off["handler_id"]]["name"],
        }
        if sign_off
        else None,
        "payment": dict(payment) if payment else None,
    }


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> dict[str, Any]:
    """Get one claim in full, with its status, decision, sign-off and payment."""
    with db.connect() as database:
        return claim_record(database, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy with its plan's limits and its add-ons' details."""
    with db.connect() as database:
        row = find(database, "SELECT data FROM policies WHERE policy_id = ?", policy_id)
    policy = json.loads(row["data"])
    return {
        **policy,
        "plan_details": PLANS[policy["plan"]],
        "add_on_details": [ADD_ONS[add_on] for add_on in policy["add_ons"]],
    }


@app.get("/api/customers/{customer_id}/claim-history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> list[dict[str, Any]]:
    """Get a customer's earlier claims, without their contact details."""
    with db.connect() as database:
        row = find(
            database, "SELECT data FROM customers WHERE customer_id = ?", customer_id
        )
    return json.loads(row["data"])["previous_claims"]


@app.get(
    "/api/policy-wording",
    operation_id="get_policy_wording",
    response_class=PlainTextResponse,
)
def get_policy_wording() -> str:
    """Get the policy wording, the contract with the customer, as Markdown."""
    return POLICY_WORDING


@app.get(
    "/api/instructions",
    operation_id="get_instructions",
    response_class=PlainTextResponse,
)
def get_instructions() -> str:
    """Get the UnderCover Agent's instructions as Markdown."""
    return INSTRUCTIONS.read_text(encoding="utf-8")


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers who can sign off payouts."""
    return list(HANDLERS.values())
