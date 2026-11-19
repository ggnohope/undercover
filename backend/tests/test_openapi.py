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
