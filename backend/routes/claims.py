"""The API's routes for claims: reading a claim, its policy and its customer's
earlier claims, and the agent's work on it, each a call to the rules in
claims.py or to the views in views.py."""

from typing import Any

from fastapi import APIRouter

from backend import claims, db, views
from backend.schemas import (
    Claim,
    ClaimState,
    ClaimSummary,
    DecisionInput,
    DecisionRecorded,
    EarlierClaim,
    PaymentInput,
    PaymentMade,
    Policy,
    ReadInput,
    Released,
    ReleaseInput,
    SectionRead,
    SignOffInput,
    Step,
    StepInput,
)

router = APIRouter()


@router.get(
    "/api/claims", operation_id="list_claims", response_model=list[ClaimSummary]
)
def list_claims() -> list[dict[str, Any]]:
    """List the claims queue with each claim's status and decision."""
    with db.connect() as connection:
        return views.queue(connection)


@router.get("/api/claims/{claim_id}", operation_id="get_claim", response_model=Claim)
def get_claim(claim_id: str) -> dict[str, Any]:
    """Get one claim in full, with its status, decision, sign-off and payment."""
    with db.connect() as connection:
        return views.claim(connection, claim_id)


@router.get(
    "/api/policies/{policy_id}", operation_id="get_policy", response_model=Policy
)
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy with its plan's limits and its add-ons' details."""
    with db.connect() as connection:
        return views.policy(connection, policy_id)


@router.get(
    "/api/customers/{customer_id}/claim-history",
    operation_id="get_claim_history",
    response_model=list[EarlierClaim],
)
def get_claim_history(customer_id: str) -> list[dict[str, Any]]:
    """Get a customer's earlier claims, without their contact details."""
    with db.connect() as connection:
        return views.claim_history(connection, customer_id)


@router.post(
    "/api/claims/{claim_id}/start",
    operation_id="start_claim",
    response_model=ClaimState,
)
def start_claim(claim_id: str) -> dict[str, str]:
    """Mark a waiting claim as in progress before the agent works on it."""
    with db.transaction() as connection:
        claims.start(connection, claim_id)
    return {"claim_id": claim_id, "status": claims.ClaimStatus.IN_PROGRESS}


@router.post(
    "/api/claims/{claim_id}/steps", operation_id="record_step", response_model=Step
)
def record_step(claim_id: str, step: StepInput) -> dict[str, Any]:
    """Record one step the agent took while working on a claim."""
    with db.transaction() as connection:
        return claims.add_step(connection, claim_id, step.text)


@router.get(
    "/api/claims/{claim_id}/steps", operation_id="list_steps", response_model=list[Step]
)
def list_steps(claim_id: str) -> list[dict[str, Any]]:
    """List the steps the agent took on a claim, oldest first."""
    with db.connect() as connection:
        return views.steps(connection, claim_id)


@router.post(
    "/api/claims/{claim_id}/reads",
    operation_id="record_read",
    response_model=SectionRead,
)
def record_read(claim_id: str, read: ReadInput) -> dict[str, str]:
    """Record a section of a document the agent read while working on a claim."""
    with db.transaction() as connection:
        return claims.add_read(connection, claim_id, read.document, read.number)


@router.post(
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


@router.post(
    "/api/claims/{claim_id}/payment",
    operation_id="pay_claim",
    response_model=PaymentMade,
)
def pay_claim(claim_id: str, payment: PaymentInput) -> dict[str, Any]:
    """Pay an approved claim its payout; over the limit it needs a sign-off."""
    with db.transaction() as connection:
        return claims.pay(connection, claim_id, payment.amount)


@router.post(
    "/api/claims/{claim_id}/sign-off",
    operation_id="sign_off_claim",
    response_model=Claim,
)
def sign_off_claim(claim_id: str, sign_off: SignOffInput) -> dict[str, Any]:
    """Sign off an approved payout over the limit as a handler, and pay it."""
    with db.transaction() as connection:
        claims.sign_off(connection, claim_id, sign_off.handler_id)
        return views.claim(connection, claim_id)


@router.post(
    "/api/claims/{claim_id}/release",
    operation_id="release_claim",
    response_model=Released,
)
def release_claim(claim_id: str, release: ReleaseInput) -> dict[str, Any]:
    """Handle a failure of the agent on a claim, and say what became of the claim."""
    with db.transaction() as connection:
        outcome = claims.release(connection, claim_id, release.error)
        return {"outcome": outcome, "claim": views.claim(connection, claim_id)}


@router.post(
    "/api/claims/{claim_id}/finish",
    operation_id="finish_claim",
    response_model=Claim,
)
def finish_claim(claim_id: str) -> dict[str, Any]:
    """Close the agent's work on a claim: refer it if undecided, pay if unpaid."""
    with db.transaction() as connection:
        claims.finish(connection, claim_id)
        return views.claim(connection, claim_id)


@router.post(
    "/api/claims/release-stopped",
    operation_id="release_stopped_claims",
    response_model=list[ClaimState],
)
def release_stopped_claims() -> list[dict[str, str]]:
    """Release every claim a stopped run left in progress, as a failure of each."""
    with db.transaction() as connection:
        return claims.release_stopped(connection)
