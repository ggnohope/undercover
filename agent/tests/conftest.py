import pytest
from fastapi.testclient import TestClient

from agent import main
from backend import db
from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "undercover.db"))
    db.reset()
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    return TestClient(app)
