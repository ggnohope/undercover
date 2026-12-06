"""Runs of the agent over the queue: the cap, the to-do list and the summary."""

from decimal import Decimal
from typing import Any, Literal

from backend import claims, store
from backend.claims import MAX_FAILURES, ClaimStatus, now
from backend.errors import Conflict, NotFound
from backend.money import dollars
from backend.store import Connection, Row

TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]


def todo_status(item: Row) -> TodoStatus:
    """Return where an item on the to-do list stands, from where its claim
    stands, so that the list keeps itself up to date."""
    match item["status"]:
        case ClaimStatus.WAITING:
            return "to_do"
        case ClaimStatus.IN_PROGRESS:
            return "in_progress"
        case _ if item["decision"] == "refer" and item["failures"] >= MAX_FAILURES:
            return "left_for_handler"
        case _:
            return "done"


def run(connection: Connection, run_id: int) -> dict[str, Any]:
    """Return a run with its to-do list."""
    row = store.run(connection, run_id)
    if row is None:
        raise NotFound(f"Run {run_id} was not found")
    return {
        **dict(row),
        "todos": [
            {
                "number": item["number"],
                "content": item["content"],
                "status": todo_status(item),
            }
            for item in store.todos(connection, run_id)
        ],
    }


def open_run(connection: Connection, run_id: int) -> dict[str, Any]:
    current = run(connection, run_id)
    if current["finished_at"] is not None:
        raise Conflict(f"Run {run_id} is finished.")
    return current


def start_claim(connection: Connection, run_id: int, claim_id: str) -> None:
    """Start a waiting claim as part of a run, within the run's cap. A claim the
    run already started, which went back in the queue, can be started again."""
    cap = open_run(connection, run_id)["cap"]
    worked = store.run_claim_ids(connection, run_id)
    if claim_id not in worked and len(worked) >= cap:
        raise Conflict(
            f"The run is capped at {cap} claims and has worked "
            f"{', '.join(worked)}, so {claim_id} stays in the queue."
        )
    claims.start(connection, claim_id)
    store.add_run_claim(connection, run_id, claim_id)


def missed(connection: Connection, run_id: int) -> list[str]:
    """Return the waiting claims the run should still work: its own claims that
    went back in the queue, and new ones while there is room in the cap."""
    cap = run(connection, run_id)["cap"]
    worked = store.run_claim_ids(connection, run_id)
    waiting = store.claim_ids(connection, ClaimStatus.WAITING)
    retries = [claim_id for claim_id in worked if claim_id in waiting]
    new = [claim_id for claim_id in waiting if claim_id not in worked]
    return retries + new[: max(cap - len(worked), 0)]


def latest(connection: Connection) -> dict[str, Any] | None:
    run_id = store.latest_run_id(connection)
    return None if run_id is None else run(connection, run_id)


def create(connection: Connection, cap: int) -> dict[str, Any]:
    return run(connection, store.insert_run(connection, cap, now()))


def plan(connection: Connection, run_id: int, claim_ids: list[str]) -> dict[str, Any]:
    """Put the waiting claims a run will work on its to-do list, in order. A run
    is planned once."""
    current = open_run(connection, run_id)
    if current["todos"]:
        raise Conflict(f"Run {run_id} already has a plan.")
    if len(claim_ids) > current["cap"]:
        raise Conflict(
            f"The run is capped at {current['cap']} claims, so its plan cannot "
            f"have {len(claim_ids)}."
        )
    if len(set(claim_ids)) < len(claim_ids):
        raise Conflict("Each claim goes on the plan once.")
    todos = []
    for claim_id in claim_ids:
        claims.require(connection, claim_id, ClaimStatus.WAITING, "planned")
        claim = claims.data(connection, claim_id)
        kind = claim["claim_type"].replace("_", " ")
        amount = dollars(Decimal(str(claim["amount_claimed"])))
        todos.append((claim_id, f"{claim_id}: {kind}, {amount}"))
    store.insert_todos(connection, run_id, todos)
    return run(connection, run_id)


def finish(connection: Connection, run_id: int, summary: str) -> dict[str, Any]:
    """Finish a run with its summary, unless it has missed a claim."""
    open_run(connection, run_id)
    left = missed(connection, run_id)
    if left:
        raise Conflict(
            "Not finished. These claims are waiting within the cap: "
            f"{', '.join(left)}. Work them, then finish."
        )
    store.finish_run(connection, run_id, now(), summary)
    return run(connection, run_id)
