"""The UnderCover claims database, seeded from data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

MIGRATIONS = Path(__file__).parent / "migrations"


def load(name: str) -> Any:
    """Load one of the JSON files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def path() -> Path:
    """Return the database file, from DATABASE_PATH or the repo root."""
    return Path(os.getenv("DATABASE_PATH", ROOT / "undercover.db"))


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database for reading. Each statement commits on its own."""
    connection = sqlite3.connect(path(), isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Open the database for a change. The write lock is taken at the start, so
    the checks a change makes still hold when it writes, even with requests
    running at the same time."""
    with connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield connection
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        connection.execute("COMMIT")


def migrations() -> list[Path]:
    """Return the migrations in order. Each file is named after the schema
    version it brings the database to, such as 0002_harness.sql."""
    return sorted(MIGRATIONS.glob("*.sql"))


def version_before_migrations(connection: sqlite3.Connection) -> int:
    """Return the schema version of a database made before migrations existed,
    which was left at version 0, from the tables it has."""
    tables = {
        row["name"] for row in connection.execute("SELECT name FROM sqlite_master")
    }
    if "claims" not in tables:
        return 0
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(claims)")}
    return 2 if "failures" in columns else 1


def migrate() -> None:
    """Bring the database's schema up to date, keeping its data. Each migration
    runs in a transaction with the version it brings the database to."""
    with connect() as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            version = version_before_migrations(connection)
            connection.execute(f"PRAGMA user_version = {version}")
        for script in migrations()[version:]:
            target = int(script.name.split("_")[0])
            connection.executescript(
                f"BEGIN;\n{script.read_text(encoding='utf-8')}\n"
                f"PRAGMA user_version = {target};\nCOMMIT;"
            )


def reset() -> None:
    """Recreate the database with every claim in the queue waiting."""
    path().unlink(missing_ok=True)
    migrate()
    with transaction() as db:
        db.executemany(
            "INSERT INTO claims (claim_id, customer_id, status, data) "
            "VALUES (?, ?, 'waiting', ?)",
            [
                (claim["claim_id"], claim["customer_id"], json.dumps(claim))
                for claim in load("claims.json")
            ],
        )
        db.executemany(
            "INSERT INTO policies (policy_id, data) VALUES (?, ?)",
            [
                (policy["policy_id"], json.dumps(policy))
                for policy in load("policies.json")
            ],
        )
        db.executemany(
            "INSERT INTO customers (customer_id, name, data) VALUES (?, ?, ?)",
            [
                (customer["customer_id"], customer["name"], json.dumps(customer))
                for customer in load("customers.json")
            ],
        )


if __name__ == "__main__":
    # Variables already set win over .env, so the e2e tests keep their own database.
    load_dotenv()
    reset()
    print(f"Reset {path()}")
