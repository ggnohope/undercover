import json

from backend.main import app
from backend.openapi import SNAPSHOT, write


def test_every_operation_is_documented(client):
    spec = client.get("/openapi.json").json()
    operations = [
        operation for path in spec["paths"].values() for operation in path.values()
    ]
    assert operations
    for operation in operations:
        assert operation["operationId"]
        assert operation["description"]
        assert "\n" not in operation["description"]


def test_every_input_is_required(client):
    spec = client.get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    for path in spec["paths"].values():
        for operation in path.values():
            assert all(param["required"] for param in operation.get("parameters", []))
            body = operation.get("requestBody")
            if body:
                assert body["required"]
                name = body["content"]["application/json"]["schema"]["$ref"]
                schema = schemas[name.split("/")[-1]]
                assert set(schema["required"]) == set(schema["properties"])


def test_the_dashboard_has_the_current_schema():
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert snapshot == app.openapi(), "The API changed: run `npm run openapi`."


def test_write(tmp_path):
    path = tmp_path / "openapi.json"
    write(path)
    assert json.loads(path.read_text(encoding="utf-8")) == app.openapi()
