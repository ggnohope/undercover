import pytest
from fastapi.testclient import TestClient

from agent.api import Backend
from backend import db
from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "undercover.db"))
    db.reset()
    return TestClient(app)


@pytest.fixture
def api(client):
    """The agent's client for a fresh backend, served in process."""
    return Backend(client)
