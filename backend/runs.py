"""Runs of the agent over the queue: the cap, the to-do list and the summary."""

from typing import Any, Literal

from backend import claims, store
from backend.claims import ClaimStatus, now
from backend.errors import Conflict, NotFound
from backend.store import Connection

TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]


def run(connection: Connection, run_id: int) -> dict[str, Any]:
    """Return a run with its to-do list."""
    row = store.run(connection, run_id)
    if row is None:
        raise NotFound(f"Run {run_id} was not found")
    return {
        **dict(row),
        "todos": [dict(todo) for todo in store.todos(connection, run_id)],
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


def write_todos(
    connection: Connection, run_id: int, todos: list[dict[str, Any]]
) -> dict[str, Any]:
    run(connection, run_id)
    store.replace_todos(connection, run_id, todos)
    return run(connection, run_id)


def update_todo(
    connection: Connection, run_id: int, number: int, status: TodoStatus
) -> dict[str, Any]:
    if not store.set_todo_status(connection, run_id, number, status):
        raise NotFound(f"Item {number} of run {run_id} was not found")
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
