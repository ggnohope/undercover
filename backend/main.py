"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from backend import db, documents

PLANS = {plan["plan"]: plan for plan in db.load("plans.json")["plans"]}
ADD_ONS = {add_on["add_on"]: add_on for add_on in db.load("plans.json")["add_ons"]}
HANDLERS = {handler["handler_id"]: handler for handler in db.load("handlers.json")}
POLICY_WORDING = (db.DATA / "policy_wording.md").read_text(encoding="utf-8")
INSTRUCTIONS = Path(__file__).parent / "instructions.md"
APPROVAL_LIMIT: float = db.load("company.json")["payout_approval_limit"]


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


def money(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def now() -> str:
    """Return the current time in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def section(document: str, number: str) -> dict[str, str]:
    """Return one section of a document, or raise 404."""
    if document not in documents.SECTIONS:
        raise HTTPException(404, f"{document} was not found")
    if number not in documents.SECTIONS[document]:
        raise HTTPException(404, f"Section {number} of {document} was not found")
    return documents.SECTIONS[document][number]


def claim_status(database: sqlite3.Connection, claim_id: str) -> str:
    """Return a claim's status, or raise 404."""
    return find(database, "SELECT status FROM claims WHERE claim_id = ?", claim_id)[
        "status"
    ]


def set_status(database: sqlite3.Connection, claim_id: str, status: str) -> None:
    """Move a claim to a new status."""
    database.execute(
        "UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id)
    )


def pay(database: sqlite3.Connection, claim_id: str, amount: float) -> dict[str, Any]:
    """Record a payment for a claim."""
    payment = {"claim_id": claim_id, "amount": amount, "paid_at": now()}
    database.execute(
        "INSERT INTO payments VALUES (:claim_id, :amount, :paid_at)", payment
    )
    return payment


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
    reads = database.execute(
        """SELECT document, number, read_at FROM reads
        WHERE claim_id = ? ORDER BY read_id""",
        (claim_id,),
    ).fetchall()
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
        "sections_read": [
            {
                **dict(read),
                "title": documents.SECTIONS[read["document"]][read["number"]]["title"],
            }
            for read in reads
        ],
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


@app.get("/api/documents/{document}", operation_id="list_sections")
def list_sections(document: str) -> list[dict[str, str]]:
    """List the numbered sections of policy_wording or claims_manual."""
    if document not in documents.SECTIONS:
        raise HTTPException(404, f"{document} was not found")
    return [
        {"number": entry["number"], "title": entry["title"]}
        for entry in documents.SECTIONS[document].values()
    ]


@app.get(
    "/api/documents/{document}/sections/{number}",
    operation_id="read_section",
    response_class=PlainTextResponse,
)
def read_section(document: str, number: str) -> str:
    """Read one numbered section of a document as Markdown."""
    return section(document, number)["text"]


@app.get("/api/search", operation_id="search_documents")
def search_documents(query: str) -> list[dict[str, Any]]:
    """Find paragraphs in the policy wording and claims manual with the query."""
    return documents.search(query)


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


class StepInput(BaseModel):
    text: str = Field(min_length=1, description="What the agent did or found")


class ReadInput(BaseModel):
    document: str = Field(description="policy_wording or claims_manual")
    number: str = Field(description="The section's number, such as 7")


class DecisionInput(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(
        ge=0, description="The payout in US dollars, 0 for a decline or referral"
    )
    reason: str = Field(
        min_length=1, description="Two or three sentences explaining the decision"
    )
    policy_section: str = Field(
        min_length=1, description="The policy wording section, such as 3. Trip Delay"
    )


class PaymentInput(BaseModel):
    amount: float = Field(gt=0, description="The approved payout in US dollars")


class SignOffInput(BaseModel):
    handler_id: str = Field(description="The handler signing off, such as HND-01")


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> dict[str, str]:
    """Mark a claim as in progress before the agent works on it."""
    with db.connect() as database:
        if claim_status(database, claim_id) not in {"waiting", "in_progress"}:
            raise HTTPException(409, f"{claim_id} already has a decision")
        set_status(database, claim_id, "in_progress")
    return {"claim_id": claim_id, "status": "in_progress"}


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: StepInput) -> dict[str, Any]:
    """Record one step the agent took while working on a claim."""
    with db.connect() as database:
        claim_status(database, claim_id)
        created_at = now()
        cursor = database.execute(
            "INSERT INTO steps (claim_id, text, created_at) VALUES (?, ?, ?)",
            (claim_id, step.text, created_at),
        )
    return {"step_id": cursor.lastrowid, "text": step.text, "created_at": created_at}


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[dict[str, Any]]:
    """List the steps the agent took on a claim, oldest first."""
    with db.connect() as database:
        claim_status(database, claim_id)
        rows = database.execute(
            """SELECT step_id, text, created_at FROM steps
            WHERE claim_id = ? ORDER BY step_id""",
            (claim_id,),
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/claims/{claim_id}/reads", operation_id="record_read")
def record_read(claim_id: str, read: ReadInput) -> dict[str, str]:
    """Record a section of a document the agent read while working on a claim."""
    title = section(read.document, read.number)["title"]
    with db.connect() as database:
        claim_status(database, claim_id)
        read_at = now()
        database.execute(
            """INSERT INTO reads (claim_id, document, number, read_at)
            VALUES (?, ?, ?, ?)""",
            (claim_id, read.document, read.number, read_at),
        )
    return {**read.model_dump(), "title": title, "read_at": read_at}


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: DecisionInput) -> dict[str, Any]:
    """Record the decision on a claim: approve with a payout, decline or refer."""
    approved = decision.decision == "approve"
    if approved and decision.payout == 0:
        raise HTTPException(409, "An approval needs a payout above $0.00.")
    if not approved and decision.payout != 0:
        raise HTTPException(409, "A decline or a referral has a payout of $0.00.")
    status = (
        "awaiting_sign_off"
        if approved and decision.payout > APPROVAL_LIMIT
        else "decided"
    )
    with db.connect() as database:
        if claim_status(database, claim_id) != "in_progress":
            raise HTTPException(409, f"{claim_id} is not in progress")
        database.execute(
            "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                decision.decision,
                decision.payout,
                decision.reason,
                decision.policy_section,
                now(),
            ),
        )
        set_status(database, claim_id, status)
    return {"claim_id": claim_id, "status": status, **decision.model_dump()}


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: PaymentInput) -> dict[str, Any]:
    """Pay an approved claim its payout; over the limit it needs a sign-off."""
    with db.connect() as database:
        claim_status(database, claim_id)
        decision = database.execute(
            "SELECT decision, payout FROM decisions WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        if decision is None or decision["decision"] != "approve":
            raise HTTPException(409, f"{claim_id} is not approved")
        if database.execute(
            "SELECT 1 FROM payments WHERE claim_id = ?", (claim_id,)
        ).fetchone():
            raise HTTPException(409, f"{claim_id} is already paid")
        payout = decision["payout"]
        if round(payment.amount, 2) != round(payout, 2):
            raise HTTPException(
                409, f"The amount must be the approved payout of {money(payout)}"
            )
        if payout > APPROVAL_LIMIT:
            raise HTTPException(
                409,
                f"A payout over {money(APPROVAL_LIMIT)} needs a handler's sign-off.",
            )
        return pay(database, claim_id, payment.amount)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: SignOffInput) -> dict[str, Any]:
    """Sign off an approved payout over the limit as a handler, and pay it."""
    if sign_off.handler_id not in HANDLERS:
        raise HTTPException(404, f"{sign_off.handler_id} was not found")
    with db.connect() as database:
        if claim_status(database, claim_id) != "awaiting_sign_off":
            raise HTTPException(409, f"{claim_id} is not waiting for sign-off")
        database.execute(
            "INSERT INTO sign_offs VALUES (?, ?, ?)",
            (claim_id, sign_off.handler_id, now()),
        )
        payout = database.execute(
            "SELECT payout FROM decisions WHERE claim_id = ?", (claim_id,)
        ).fetchone()["payout"]
        pay(database, claim_id, payout)
        set_status(database, claim_id, "decided")
        return claim_record(database, claim_id)
