import sqlite3

from fastapi.testclient import TestClient

from backend import db
from backend.main import app

PILOT = (db.MIGRATIONS / "0001_pilot.sql").read_text(encoding="utf-8")


def pilot_database(path):
    """Make a database as the pilot left it: its schema at user_version 0, with
    one claim decided, paid and with a step."""
    connection = sqlite3.connect(path)
    connection.executescript(PILOT)
    connection.executescript(
        """
        INSERT INTO claims VALUES ('CLM-1001', 'CUS-1001', 'decided', '{}');
        INSERT INTO decisions VALUES
            ('CLM-1001', 'approve', 420.0, 'Covered.', '3. Trip Delay', 'then');
        INSERT INTO payments VALUES ('CLM-1001', 420.0, 'then');
        INSERT INTO steps (claim_id, text, created_at)
            VALUES ('CLM-1001', 'Read the claim', 'then');
        """
    )
    connection.close()


def query(path, sql):
    connection = sqlite3.connect(path)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def latest_version():
    return int(db.migrations()[-1].name.split("_")[0])


def test_a_pilot_database_is_brought_up_to_date_without_losing_a_row(
    tmp_path, monkeypatch
):
    path = tmp_path / "pilot.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    pilot_database(path)
    db.migrate()
    assert query(path, "PRAGMA user_version") == [(latest_version(),)]
    assert query(path, "SELECT claim_id, status, failures FROM claims") == [
        ("CLM-1001", "decided", 0)
    ]
    assert query(path, "SELECT decision, payout_cents, reason FROM decisions") == [
        ("approve", 42000, "Covered.")
    ]
    assert query(path, "SELECT amount_cents FROM payments") == [(42000,)]
    assert query(path, "SELECT text FROM steps") == [("Read the claim",)]
    assert query(path, "SELECT count(*) FROM runs") == [(0,)]


def test_migrating_twice_changes_nothing(tmp_path, monkeypatch):
    path = tmp_path / "pilot.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    pilot_database(path)
    db.migrate()
    db.migrate()
    assert query(path, "PRAGMA user_version") == [(latest_version(),)]


def test_a_new_database_is_at_the_latest_version(client):
    assert query(db.path(), "PRAGMA user_version") == [(latest_version(),)]


def test_startup_migrates_an_existing_database(tmp_path, monkeypatch):
    path = tmp_path / "pilot.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    pilot_database(path)
    with TestClient(app):
        pass
    assert query(path, "PRAGMA user_version") == [(latest_version(),)]


def test_a_harness_database_made_before_migrations_is_recognized(tmp_path, monkeypatch):
    path = tmp_path / "harness.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    connection = sqlite3.connect(path)
    connection.executescript(PILOT)
    connection.executescript(
        (db.MIGRATIONS / "0002_harness.sql").read_text(encoding="utf-8")
    )
    connection.executescript(
        """
        INSERT INTO runs (cap, started_at) VALUES (1, 'then');
        INSERT INTO todos VALUES (1, 1, 'CLM-1001: trip delay, $420.00', 'done');
        """
    )
    connection.close()
    db.migrate()
    assert query(path, "PRAGMA user_version") == [(latest_version(),)]
    assert query(path, "SELECT claim_id, content FROM todos") == [
        ("CLM-1001", "CLM-1001: trip delay, $420.00")
    ]
