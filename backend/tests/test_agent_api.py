from fastapi.testclient import TestClient

from backend.agent_api import OPERATIONS
from backend.main import app
from backend.tests.signin import as_agent, as_handler

client = TestClient(app)
PATH = "/api/agent/openapi.json"


def document() -> dict:
    response = client.get(PATH, headers=as_agent())
    assert response.status_code == 200
    return response.json()


def operations(doc: dict) -> dict[str, dict]:
    return {
        operation["operationId"]: operation
        for path in doc["paths"].values()
        for operation in path.values()
    }


def test_the_document_has_exactly_the_claim_agents_operations():
    found = operations(document())
    assert set(found) == OPERATIONS
    assert {
        "get_claim",
        "get_policy",
        "get_customer",
        "list_sections",
        "read_section",
        "calculate_payout",
        "record_decision",
        "pay_claim",
    } == OPERATIONS


def test_the_document_has_no_servers_and_no_key_input():
    doc = document()
    assert "servers" not in doc
    for operation in operations(doc).values():
        names = {p["name"].lower() for p in operation.get("parameters", [])}
        assert "x-api-key" not in names


def test_each_operation_keeps_its_docstring_and_the_payment_its_amount():
    doc = document()
    found = operations(doc)
    for operation in found.values():
        assert operation["description"]
        assert "\n" not in operation["description"]
    body = found["pay_claim"]["requestBody"]["content"]["application/json"]
    schema = doc["components"]["schemas"][body["schema"]["$ref"].split("/")[-1]]
    assert list(schema["properties"]) == ["amount"]


def test_the_document_needs_the_key_or_a_handler():
    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers=as_handler()).status_code == 200
