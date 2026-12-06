"""The UnderCover backend's HTTP API. Each route turns a request into a call to
the rules in claims.py or runs.py, and the result into a response."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from backend import claims, db, documents, reference, runs
from backend.errors import Conflict, NotFound
from backend.schemas import (
    Claim,
    ClaimState,
    ClaimSummary,
    DecisionInput,
    DecisionRecorded,
    EarlierClaim,
    FinishInput,
    Handler,
    Health,
    PaymentInput,
    PaymentMade,
    Policy,
    ReadInput,
    Released,
    ReleaseInput,
    Run,
    RunInput,
    SearchHit,
    Section,
    SectionRead,
    SignOffInput,
    Step,
    StepInput,
    TodosInput,
    TodoStatusInput,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Variables already set win over .env, so the e2e tests keep their own database.
    load_dotenv()
    if db.path().exists():
        db.migrate()
    else:
        db.reset()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


@app.exception_handler(NotFound)
def not_found(_: Request, error: NotFound) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=404)


@app.exception_handler(Conflict)
def conflict(_: Request, error: Conflict) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.get("/api/health", operation_id="health", response_model=Health)
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims", response_model=list[ClaimSummary])
def list_claims() -> list[dict[str, Any]]:
    """List the claims queue with each claim's status and decision."""
    with db.connect() as connection:
        return claims.queue(connection)


@app.get("/api/claims/{claim_id}", operation_id="get_claim", response_model=Claim)
def get_claim(claim_id: str) -> dict[str, Any]:
    """Get one claim in full, with its status, decision, sign-off and payment."""
    with db.connect() as connection:
        return claims.claim(connection, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy", response_model=Policy)
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy with its plan's limits and its add-ons' details."""
    with db.connect() as connection:
        return claims.policy(connection, policy_id)


@app.get(
    "/api/customers/{customer_id}/claim-history",
    operation_id="get_claim_history",
    response_model=list[EarlierClaim],
)
def get_claim_history(customer_id: str) -> list[dict[str, Any]]:
    """Get a customer's earlier claims, without their contact details."""
    with db.connect() as connection:
        return claims.claim_history(connection, customer_id)


@app.get(
    "/api/documents/{document}",
    operation_id="list_sections",
    response_model=list[Section],
)
def list_sections(document: str) -> list[dict[str, str]]:
    """List the numbered sections of policy_wording or claims_manual."""
    return documents.contents(document)


@app.get(
    "/api/documents/{document}/sections/{number}",
    operation_id="read_section",
    response_class=PlainTextResponse,
)
def read_section(document: str, number: str) -> str:
    """Read one numbered section of a document as Markdown."""
    return documents.section(document, number)["text"]


@app.get("/api/search", operation_id="search_documents", response_model=list[SearchHit])
def search_documents(query: str) -> list[dict[str, Any]]:
    """Find paragraphs in the policy wording and claims manual with the query."""
    return documents.search(query)


@app.get(
    "/api/instructions/{name}",
    operation_id="get_instructions",
    response_class=PlainTextResponse,
)
def get_instructions(name: str) -> str:
    """Get the agent's instructions for the queue or for a claim, as Markdown."""
    return reference.instructions(name)


@app.get("/api/handlers", operation_id="list_handlers", response_model=list[Handler])
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers who can sign off payouts."""
    return list(reference.handlers().values())


@app.post(
    "/api/claims/{claim_id}/start",
    operation_id="start_claim",
    response_model=ClaimState,
)
def start_claim(claim_id: str) -> dict[str, str]:
    """Mark a waiting claim as in progress before the agent works on it."""
    with db.transaction() as connection:
        claims.start(connection, claim_id)
    return {"claim_id": claim_id, "status": claims.ClaimStatus.IN_PROGRESS}


@app.post(
    "/api/claims/{claim_id}/steps", operation_id="record_step", response_model=Step
)
def record_step(claim_id: str, step: StepInput) -> dict[str, Any]:
    """Record one step the agent took while working on a claim."""
    with db.transaction() as connection:
        return claims.add_step(connection, claim_id, step.text)


@app.get(
    "/api/claims/{claim_id}/steps", operation_id="list_steps", response_model=list[Step]
)
def list_steps(claim_id: str) -> list[dict[str, Any]]:
    """List the steps the agent took on a claim, oldest first."""
    with db.connect() as connection:
        return claims.steps(connection, claim_id)


@app.post(
    "/api/claims/{claim_id}/reads",
    operation_id="record_read",
    response_model=SectionRead,
)
def record_read(claim_id: str, read: ReadInput) -> dict[str, str]:
    """Record a section of a document the agent read while working on a claim."""
    with db.transaction() as connection:
        return claims.add_read(connection, claim_id, read.document, read.number)


@app.post(
    "/api/claims/{claim_id}/decision",
    operation_id="record_decision",
    response_model=DecisionRecorded,
)
def record_decision(claim_id: str, decision: DecisionInput) -> dict[str, Any]:
    """Record the decision on a claim: approve with a payout, decline or refer."""
    with db.transaction() as connection:
        status = claims.decide(
            connection, claim_id, claims.Decision(**decision.model_dump())
        )
    return {"claim_id": claim_id, "status": status, **decision.model_dump()}


@app.post(
    "/api/claims/{claim_id}/payment",
    operation_id="pay_claim",
    response_model=PaymentMade,
)
def pay_claim(claim_id: str, payment: PaymentInput) -> dict[str, Any]:
    """Pay an approved claim its payout; over the limit it needs a sign-off."""
    with db.transaction() as connection:
        return claims.pay(connection, claim_id, payment.amount)


@app.post(
    "/api/claims/{claim_id}/sign-off",
    operation_id="sign_off_claim",
    response_model=Claim,
)
def sign_off_claim(claim_id: str, sign_off: SignOffInput) -> dict[str, Any]:
    """Sign off an approved payout over the limit as a handler, and pay it."""
    with db.transaction() as connection:
        claims.sign_off(connection, claim_id, sign_off.handler_id)
        return claims.claim(connection, claim_id)


@app.post(
    "/api/claims/{claim_id}/release",
    operation_id="release_claim",
    response_model=Released,
)
def release_claim(claim_id: str, release: ReleaseInput) -> dict[str, Any]:
    """Handle a failure of the agent on a claim, and say what became of the claim."""
    with db.transaction() as connection:
        outcome = claims.release(connection, claim_id, release.error)
        return {"outcome": outcome, "claim": claims.claim(connection, claim_id)}


@app.post(
    "/api/claims/{claim_id}/finish",
    operation_id="finish_claim",
    response_model=Claim,
)
def finish_claim(claim_id: str) -> dict[str, Any]:
    """Close the agent's work on a claim: refer it if undecided, pay if unpaid."""
    with db.transaction() as connection:
        claims.finish(connection, claim_id)
        return claims.claim(connection, claim_id)


@app.post(
    "/api/claims/release-stopped",
    operation_id="release_stopped_claims",
    response_model=list[ClaimState],
)
def release_stopped_claims() -> list[dict[str, str]]:
    """Release every claim a stopped run left in progress, as a failure of each."""
    with db.transaction() as connection:
        return claims.release_stopped(connection)


@app.post("/api/runs", operation_id="create_run", response_model=Run)
def create_run(run: RunInput) -> dict[str, Any]:
    """Start a run of the agent over the queue, capped at a number of claims."""
    with db.transaction() as connection:
        return runs.create(connection, run.cap)


@app.post(
    "/api/runs/{run_id}/claims/{claim_id}",
    operation_id="start_run_claim",
    response_model=ClaimState,
)
def start_run_claim(run_id: int, claim_id: str) -> dict[str, str]:
    """Start a waiting claim as part of a run, within the run's cap."""
    with db.transaction() as connection:
        runs.start_claim(connection, run_id, claim_id)
    return {"claim_id": claim_id, "status": claims.ClaimStatus.IN_PROGRESS}


@app.get(
    "/api/runs/{run_id}/missed",
    operation_id="list_missed_claims",
)
def list_missed_claims(run_id: int) -> list[str]:
    """List the waiting claims a run should still work, within its cap."""
    with db.connect() as connection:
        return runs.missed(connection, run_id)


@app.get("/api/runs/latest", operation_id="get_latest_run", response_model=Run | None)
def get_latest_run() -> dict[str, Any] | None:
    """Get the latest run with its to-do list, or null before the first run."""
    with db.connect() as connection:
        return runs.latest(connection)


@app.get("/api/runs/{run_id}", operation_id="get_run", response_model=Run)
def get_run(run_id: int) -> dict[str, Any]:
    """Get a run with its to-do list and, once it is finished, its summary."""
    with db.connect() as connection:
        return runs.run(connection, run_id)


@app.put("/api/runs/{run_id}/todos", operation_id="write_todos", response_model=Run)
def write_todos(run_id: int, todos: TodosInput) -> dict[str, Any]:
    """Replace a run's to-do list."""
    with db.transaction() as connection:
        return runs.write_todos(
            connection, run_id, [todo.model_dump() for todo in todos.todos]
        )


@app.post(
    "/api/runs/{run_id}/todos/{number}", operation_id="update_todo", response_model=Run
)
def update_todo(run_id: int, number: int, todo: TodoStatusInput) -> dict[str, Any]:
    """Set the status of one item on a run's to-do list."""
    with db.transaction() as connection:
        return runs.update_todo(connection, run_id, number, todo.status)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run", response_model=Run)
def finish_run(run_id: int, finish: FinishInput) -> dict[str, Any]:
    """Finish a run with a short summary for the handlers."""
    with db.transaction() as connection:
        return runs.finish(connection, run_id, finish.summary)
