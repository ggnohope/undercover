"""The API's routes for runs of the agent over the queue, each a call to the
rules in runs.py."""

from typing import Any

from fastapi import APIRouter

from backend import claims, db, runs
from backend.schemas import (
    ClaimState,
    FinishInput,
    PlanInput,
    Run,
    RunInput,
)

router = APIRouter()


@router.post("/api/runs", operation_id="create_run", response_model=Run)
def create_run(run: RunInput) -> dict[str, Any]:
    """Start a run of the agent over the queue, capped at a number of claims."""
    with db.transaction() as connection:
        return runs.create(connection, run.cap)


@router.post(
    "/api/runs/{run_id}/claims/{claim_id}",
    operation_id="start_run_claim",
    response_model=ClaimState,
)
def start_run_claim(run_id: int, claim_id: str) -> dict[str, str]:
    """Start a waiting claim as part of a run, within the run's cap."""
    with db.transaction() as connection:
        runs.start_claim(connection, run_id, claim_id)
    return {"claim_id": claim_id, "status": claims.ClaimStatus.IN_PROGRESS}


@router.get(
    "/api/runs/{run_id}/missed",
    operation_id="list_missed_claims",
)
def list_missed_claims(run_id: int) -> list[str]:
    """List the waiting claims a run should still work, within its cap."""
    with db.connect() as connection:
        return runs.missed(connection, run_id)


@router.get(
    "/api/runs/latest", operation_id="get_latest_run", response_model=Run | None
)
def get_latest_run() -> dict[str, Any] | None:
    """Get the latest run with its to-do list, or null before the first run."""
    with db.connect() as connection:
        return runs.latest(connection)


@router.get("/api/runs/{run_id}", operation_id="get_run", response_model=Run)
def get_run(run_id: int) -> dict[str, Any]:
    """Get a run with its to-do list and, once it is finished, its summary."""
    with db.connect() as connection:
        return runs.run(connection, run_id)


@router.put("/api/runs/{run_id}/todos", operation_id="plan_run", response_model=Run)
def plan_run(run_id: int, plan: PlanInput) -> dict[str, Any]:
    """Put the claims a run will work on its to-do list, which follows them."""
    with db.transaction() as connection:
        return runs.plan(connection, run_id, plan.claim_ids)


@router.post("/api/runs/{run_id}/finish", operation_id="finish_run", response_model=Run)
def finish_run(run_id: int, finish: FinishInput) -> dict[str, Any]:
    """Finish a run with a short summary for the handlers."""
    with db.transaction() as connection:
        return runs.finish(connection, run_id, finish.summary)
