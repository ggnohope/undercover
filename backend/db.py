"""The UnderCover claims database, seeded from data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Variables already set win over .env, so the e2e tests keep their own database.
load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    failures INTEGER NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY,
    decision TEXT NOT NULL,
    payout REAL NOT NULL,
    reason TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE reads (
    read_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    document TEXT NOT NULL,
    number TEXT NOT NULL,
    read_at TEXT NOT NULL
);
CREATE TABLE sign_offs (
    claim_id TEXT PRIMARY KEY,
    handler_id TEXT NOT NULL,
    signed_off_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY,
    amount REAL NOT NULL,
    paid_at TEXT NOT NULL
);
CREATE TABLE runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cap INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    summary TEXT
);
CREATE TABLE todos (
    run_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    content TEXT NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY (run_id, number)
);
"""


def load(name: str) -> Any:
    """Load one of the JSON files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def path() -> Path:
    """Return the database file, from DATABASE_PATH or the repo root."""
    return Path(os.getenv("DATABASE_PATH", ROOT / "undercover.db"))


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database, commit on success and close afterwards."""
    connection = sqlite3.connect(path())
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def reset() -> None:
    """Recreate the database with every claim in the queue waiting."""
    path().unlink(missing_ok=True)
    with connect() as db:
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO claims VALUES (?, ?, 'waiting', 0, ?)",
            [
                (claim["claim_id"], claim["customer_id"], json.dumps(claim))
                for claim in load("claims.json")
            ],
        )
        db.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [
                (policy["policy_id"], json.dumps(policy))
                for policy in load("policies.json")
            ],
        )
        db.executemany(
            "INSERT INTO customers VALUES (?, ?, ?)",
            [
                (customer["customer_id"], customer["name"], json.dumps(customer))
                for customer in load("customers.json")
            ],
        )


if __name__ == "__main__":
    reset()
    print(f"Reset {path()}")
