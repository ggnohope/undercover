"""Write the backend's OpenAPI schema for the dashboard, whose contract test
checks its fixtures and requests against it. Run `npm run openapi` after a
change to the API."""

import json
from pathlib import Path

from backend import db
from backend.main import app

SNAPSHOT = db.ROOT / "dashboard" / "src" / "openapi.json"


def write(path: Path = SNAPSHOT) -> None:
    path.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write()
