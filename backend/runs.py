"""Runs of the agent over the queue: the cap, the to-do list and the summary."""

from typing import Any, Literal

from backend import store
from backend.claims import now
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
    run(connection, run_id)
    if not store.finish_run(connection, run_id, now(), summary):
        raise Conflict(f"Run {run_id} is already finished")
    return run(connection, run_id)
