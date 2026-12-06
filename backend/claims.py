"""UnderCover's rules for a claim: where it stands, how it is decided, paid and
signed off, and what a failure of the agent means for it."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from backend import documents, reference, store
from backend.errors import Conflict, NotFound
from backend.money import dollars, from_cents, to_cents
from backend.store import Connection

DecisionKind = Literal["approve", "decline", "refer"]
ReleaseOutcome = Literal["requeued", "referred", "already_decided"]

# A claim the agent fails on this many times is referred to a handler.
MAX_FAILURES = 2
STOPPED_RUN = "The previous run stopped while working on this claim"


@dataclass(frozen=True)
class Decision:
    decision: DecisionKind
    payout: Decimal
    reason: str
    policy_section: str


class ClaimStatus(StrEnum):
    WAITING = "waiting"
    IN_PROGRESS = "in_progress"
    AWAITING_SIGN_OFF = "awaiting_sign_off"
    DECIDED = "decided"


# Every move a claim can make. A decided claim never moves again.
TRANSITIONS: dict[ClaimStatus, frozenset[ClaimStatus]] = {
    ClaimStatus.WAITING: frozenset({ClaimStatus.IN_PROGRESS}),
    ClaimStatus.IN_PROGRESS: frozenset(
        {ClaimStatus.WAITING, ClaimStatus.AWAITING_SIGN_OFF, ClaimStatus.DECIDED}
    ),
    ClaimStatus.AWAITING_SIGN_OFF: frozenset({ClaimStatus.DECIDED}),
    ClaimStatus.DECIDED: frozenset(),
}


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def status(connection: Connection, claim_id: str) -> ClaimStatus:
    found = store.claim_status(connection, claim_id)
    if found is None:
        raise NotFound(f"{claim_id} was not found")
    return ClaimStatus(found)


def require(
    connection: Connection, claim_id: str, expected: ClaimStatus, action: str
) -> None:
    """Raise a conflict unless the claim is in the expected status. The action
    completes "so it cannot be ...", such as "started"."""
    current = status(connection, claim_id)
    if current != expected:
        raise Conflict(
            f"{claim_id} is {current.replace('_', ' ')}, so it cannot be {action}."
        )


def move(
    connection: Connection,
    claim_id: str,
    source: ClaimStatus,
    target: ClaimStatus,
    action: str,
) -> None:
    """Move a claim along one of the transitions, if it is in the source status.

    Every change runs in a transaction that holds the write lock, so the check
    still holds when the status is set."""
    if target not in TRANSITIONS[source]:
        raise ValueError(f"A claim cannot move from {source} to {target}")
    require(connection, claim_id, source, action)
    store.set_claim_status(connection, claim_id, target)


def add_step(connection: Connection, claim_id: str, text: str) -> dict[str, Any]:
    status(connection, claim_id)
    created_at = now()
    step_id = store.insert_step(connection, claim_id, text, created_at)
    return {"step_id": step_id, "text": text, "created_at": created_at}


def add_read(
    connection: Connection, claim_id: str, document: str, number: str
) -> dict[str, str]:
    title = documents.section(document, number)["title"]
    status(connection, claim_id)
    read_at = now()
    store.insert_read(connection, claim_id, document, number, read_at)
    return {"document": document, "number": number, "title": title, "read_at": read_at}


def start(connection: Connection, claim_id: str) -> None:
    move(connection, claim_id, ClaimStatus.WAITING, ClaimStatus.IN_PROGRESS, "started")


def decide(connection: Connection, claim_id: str, decision: Decision) -> ClaimStatus:
    """Record the decision on a claim in progress, and return its new status: an
    approval over the limit waits for a handler's sign-off."""
    approved = decision.decision == "approve"
    if approved and decision.payout == 0:
        raise Conflict("An approval needs a payout above $0.00.")
    if not approved and decision.payout != 0:
        raise Conflict("A decline or a referral has a payout of $0.00.")
    target = (
        ClaimStatus.AWAITING_SIGN_OFF
        if approved and decision.payout > reference.approval_limit()
        else ClaimStatus.DECIDED
    )
    move(connection, claim_id, ClaimStatus.IN_PROGRESS, target, "decided")
    store.insert_decision(
        connection,
        {
            "claim_id": claim_id,
            "decision": decision.decision,
            "payout_cents": to_cents(decision.payout),
            "reason": decision.reason,
            "policy_section": decision.policy_section,
            "decided_at": now(),
        },
    )
    return target


def approved_payout(connection: Connection, claim_id: str) -> Decimal:
    decision = store.decision(connection, claim_id)
    if decision is None or decision["decision"] != "approve":
        raise Conflict(f"{claim_id} is not approved")
    return from_cents(decision["payout_cents"])


def record_payment(
    connection: Connection, claim_id: str, amount: Decimal
) -> dict[str, Any]:
    paid_at = now()
    store.insert_payment(connection, claim_id, to_cents(amount), paid_at)
    return {"claim_id": claim_id, "amount": amount, "paid_at": paid_at}


def pay(connection: Connection, claim_id: str, amount: Decimal) -> dict[str, Any]:
    """Pay an approved claim its payout, unless it needs a handler's sign-off."""
    status(connection, claim_id)
    payout = approved_payout(connection, claim_id)
    if store.payment(connection, claim_id):
        raise Conflict(f"{claim_id} is already paid")
    if amount != payout:
        raise Conflict(f"The amount must be the approved payout of {dollars(payout)}")
    limit = reference.approval_limit()
    if payout > limit:
        raise Conflict(f"A payout over {dollars(limit)} needs a handler's sign-off.")
    return record_payment(connection, claim_id, amount)


def sign_off(connection: Connection, claim_id: str, handler_id: str) -> None:
    """Sign off an approved payout over the limit as a handler, and pay it."""
    if handler_id not in reference.handlers():
        raise NotFound(f"{handler_id} was not found")
    move(
        connection,
        claim_id,
        ClaimStatus.AWAITING_SIGN_OFF,
        ClaimStatus.DECIDED,
        "signed off",
    )
    store.insert_sign_off(connection, claim_id, handler_id, now())
    record_payment(connection, claim_id, approved_payout(connection, claim_id))


def settle(connection: Connection, claim_id: str) -> None:
    """Pay an approval within the limit that the agent left unpaid."""
    decision = store.decision(connection, claim_id)
    if (
        decision is not None
        and decision["decision"] == "approve"
        and status(connection, claim_id) == ClaimStatus.DECIDED
        and store.payment(connection, claim_id) is None
    ):
        amount = from_cents(decision["payout_cents"])
        record_payment(connection, claim_id, amount)
        add_step(connection, claim_id, f"Paid {dollars(amount)}, left unpaid.")


def finish(connection: Connection, claim_id: str) -> None:
    """Close the agent's work on a claim once it stops: refer a claim it left
    without a decision, and pay an approval it left unpaid."""
    current = status(connection, claim_id)
    if current == ClaimStatus.WAITING:
        raise Conflict(f"{claim_id} is waiting, so it cannot be finished.")
    if current == ClaimStatus.IN_PROGRESS:
        reason = "The agent finished without a decision."
        decide(connection, claim_id, Decision("refer", Decimal(0), reason, "None"))
        add_step(connection, claim_id, "Referred: the agent left no decision.")
    settle(connection, claim_id)


def release(connection: Connection, claim_id: str, error: str) -> ReleaseOutcome:
    """Handle a failure of the agent on a claim. A claim in progress goes back in
    the queue, or to a handler once it has failed too often. A claim already
    decided keeps its decision, and an approval left unpaid is paid."""
    error = error.rstrip(".")
    if status(connection, claim_id) in {
        ClaimStatus.AWAITING_SIGN_OFF,
        ClaimStatus.DECIDED,
    }:
        add_step(connection, claim_id, f"Failed after its decision: {error}.")
        settle(connection, claim_id)
        return "already_decided"
    require(connection, claim_id, ClaimStatus.IN_PROGRESS, "released")
    if store.add_failure(connection, claim_id) < MAX_FAILURES:
        move(
            connection,
            claim_id,
            ClaimStatus.IN_PROGRESS,
            ClaimStatus.WAITING,
            "released",
        )
        add_step(connection, claim_id, f"Failed: {error}. Back in the queue.")
        return "requeued"
    reason = (
        "The agent failed on this claim twice, most recently with: "
        f"{error}. A handler needs to decide it."
    )
    decide(connection, claim_id, Decision("refer", Decimal(0), reason, "None"))
    add_step(connection, claim_id, "Failed twice. Left for a handler.")
    return "referred"


def release_stopped(connection: Connection) -> list[dict[str, str]]:
    """Release every claim left in progress by a run that stopped, counting it as
    a failure, and return where each claim now stands."""
    released = []
    for claim_id in store.claim_ids(connection, ClaimStatus.IN_PROGRESS):
        release(connection, claim_id, STOPPED_RUN)
        released.append({"claim_id": claim_id, "status": status(connection, claim_id)})
    return released


def data(connection: Connection, claim_id: str) -> dict[str, Any]:
    """Return a claim as the customer submitted it."""
    row = store.claim(connection, claim_id)
    if row is None:
        raise NotFound(f"{claim_id} was not found")
    return json.loads(row["data"])
