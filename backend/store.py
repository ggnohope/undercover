"""Every SQL statement the backend runs, and nothing else."""

import sqlite3
from typing import Any

Connection = sqlite3.Connection
Row = sqlite3.Row


def claim_status(connection: Connection, claim_id: str) -> str | None:
    row = connection.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return None if row is None else row["status"]


def set_claim_status(connection: Connection, claim_id: str, status: str) -> None:
    connection.execute(
        "UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id)
    )


def add_failure(connection: Connection, claim_id: str) -> int:
    """Count one more failure on a claim and return its failures."""
    return connection.execute(
        "UPDATE claims SET failures = failures + 1 WHERE claim_id = ? "
        "RETURNING failures",
        (claim_id,),
    ).fetchall()[0]["failures"]


def queue(connection: Connection) -> list[Row]:
    return connection.execute(
        """SELECT c.data, c.status, c.failures, cu.name, d.decision, d.payout_cents
        FROM claims c
        JOIN customers cu USING (customer_id)
        LEFT JOIN decisions d USING (claim_id)
        ORDER BY c.claim_id"""
    ).fetchall()


def claim(connection: Connection, claim_id: str) -> Row | None:
    return connection.execute(
        """SELECT c.data, c.status, c.failures, cu.name FROM claims c
        JOIN customers cu USING (customer_id) WHERE claim_id = ?""",
        (claim_id,),
    ).fetchone()


def claim_ids(connection: Connection, status: str) -> list[str]:
    rows = connection.execute(
        "SELECT claim_id FROM claims WHERE status = ? ORDER BY claim_id", (status,)
    ).fetchall()
    return [row["claim_id"] for row in rows]


def decision(connection: Connection, claim_id: str) -> Row | None:
    return connection.execute(
        """SELECT decision, payout_cents, reason, policy_section, decided_at
        FROM decisions WHERE claim_id = ?""",
        (claim_id,),
    ).fetchone()


def insert_decision(connection: Connection, decision: dict[str, Any]) -> None:
    connection.execute(
        """INSERT INTO decisions
        (claim_id, decision, payout_cents, reason, policy_section, decided_at)
        VALUES
        (:claim_id, :decision, :payout_cents, :reason, :policy_section, :decided_at)""",
        decision,
    )


def sign_off(connection: Connection, claim_id: str) -> Row | None:
    return connection.execute(
        "SELECT handler_id, signed_off_at FROM sign_offs WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()


def insert_sign_off(
    connection: Connection, claim_id: str, handler_id: str, signed_off_at: str
) -> None:
    connection.execute(
        "INSERT INTO sign_offs VALUES (?, ?, ?)", (claim_id, handler_id, signed_off_at)
    )


def payment(connection: Connection, claim_id: str) -> Row | None:
    return connection.execute(
        "SELECT amount_cents, paid_at FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()


def insert_payment(
    connection: Connection, claim_id: str, amount_cents: int, paid_at: str
) -> None:
    connection.execute(
        "INSERT INTO payments (claim_id, amount_cents, paid_at) VALUES (?, ?, ?)",
        (claim_id, amount_cents, paid_at),
    )


def steps(connection: Connection, claim_id: str) -> list[Row]:
    return connection.execute(
        """SELECT step_id, text, created_at FROM steps
        WHERE claim_id = ? ORDER BY step_id""",
        (claim_id,),
    ).fetchall()


def insert_step(
    connection: Connection, claim_id: str, text: str, created_at: str
) -> int:
    cursor = connection.execute(
        "INSERT INTO steps (claim_id, text, created_at) VALUES (?, ?, ?)",
        (claim_id, text, created_at),
    )
    return cursor.lastrowid or 0


def reads(connection: Connection, claim_id: str) -> list[Row]:
    return connection.execute(
        """SELECT document, number, read_at FROM reads
        WHERE claim_id = ? ORDER BY read_id""",
        (claim_id,),
    ).fetchall()


def insert_read(
    connection: Connection, claim_id: str, document: str, number: str, read_at: str
) -> None:
    connection.execute(
        """INSERT INTO reads (claim_id, document, number, read_at)
        VALUES (?, ?, ?, ?)""",
        (claim_id, document, number, read_at),
    )


def policy(connection: Connection, policy_id: str) -> Row | None:
    return connection.execute(
        "SELECT data FROM policies WHERE policy_id = ?", (policy_id,)
    ).fetchone()


def customer(connection: Connection, customer_id: str) -> Row | None:
    return connection.execute(
        "SELECT data FROM customers WHERE customer_id = ?", (customer_id,)
    ).fetchone()


def insert_run(connection: Connection, cap: int, started_at: str) -> int:
    cursor = connection.execute(
        "INSERT INTO runs (cap, started_at) VALUES (?, ?)", (cap, started_at)
    )
    return cursor.lastrowid or 0


def run(connection: Connection, run_id: int) -> Row | None:
    return connection.execute(
        "SELECT * FROM runs WHERE run_id = ?", (run_id,)
    ).fetchone()


def latest_run_id(connection: Connection) -> int | None:
    return connection.execute("SELECT max(run_id) FROM runs").fetchone()[0]


def finish_run(
    connection: Connection, run_id: int, finished_at: str, summary: str
) -> bool:
    """Finish a run, and say whether it was still open."""
    cursor = connection.execute(
        """UPDATE runs SET finished_at = ?, summary = ?
        WHERE run_id = ? AND finished_at IS NULL""",
        (finished_at, summary, run_id),
    )
    return cursor.rowcount == 1


def todos(connection: Connection, run_id: int) -> list[Row]:
    return connection.execute(
        "SELECT number, content, status FROM todos WHERE run_id = ? ORDER BY number",
        (run_id,),
    ).fetchall()


def replace_todos(
    connection: Connection, run_id: int, todos: list[dict[str, Any]]
) -> None:
    connection.execute("DELETE FROM todos WHERE run_id = ?", (run_id,))
    connection.executemany(
        "INSERT INTO todos VALUES (?, ?, ?, ?)",
        [
            (run_id, number, todo["content"], todo["status"])
            for number, todo in enumerate(todos, start=1)
        ],
    )


def set_todo_status(
    connection: Connection, run_id: int, number: int, status: str
) -> bool:
    """Set one to-do item's status, and say whether the item exists."""
    cursor = connection.execute(
        "UPDATE todos SET status = ? WHERE run_id = ? AND number = ?",
        (status, run_id, number),
    )
    return cursor.rowcount == 1


def run_claim_ids(connection: Connection, run_id: int) -> list[str]:
    """Return the claims a run has started, in the order it started them."""
    rows = connection.execute(
        "SELECT claim_id FROM run_claims WHERE run_id = ? ORDER BY rowid", (run_id,)
    ).fetchall()
    return [row["claim_id"] for row in rows]


def add_run_claim(connection: Connection, run_id: int, claim_id: str) -> None:
    connection.execute(
        "INSERT OR IGNORE INTO run_claims (run_id, claim_id) VALUES (?, ?)",
        (run_id, claim_id),
    )
