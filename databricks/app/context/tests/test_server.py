import json

from starlette.testclient import TestClient

from context import server

ACCEPT = "application/json, text/event-stream"


def rpc(method: str, params: dict) -> dict:
    """One MCP request, answered by a server of its own, as one behind Databricks'
    proxy."""
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    app = server.build_server(server.BEHIND_THE_PROXY).streamable_http_app()
    headers = {"accept": ACCEPT, "host": "undercover-1.aws.databricksapps.com"}
    with TestClient(app) as client:
        response = client.post("/mcp", json=request, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["result"]


def test_the_tools_are_listed_and_called():
    tools = rpc("tools/list", {})["tools"]
    assert [t["name"] for t in tools] == [
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
    ]
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    assert all("\n" not in t["description"] for t in tools)
    called = rpc(
        "tools/call", {"name": "lookup_term", "arguments": {"term": "Carrier"}}
    )
    assert called["isError"] is False
    assert json.loads(called["content"][0]["text"])["file"] == "glossary.yaml"


def test_no_tool_has_an_optional_input():
    for tool in rpc("tools/list", {})["tools"]:
        schema = tool["inputSchema"]
        assert set(schema.get("required", [])) == set(schema["properties"]), tool


def test_a_refusal_is_an_error_result():
    arguments = {"document": "manual", "number": 99}
    called = rpc("tools/call", {"name": "read_section", "arguments": arguments})
    assert called["isError"] is True
    assert "No section 99 in the manual" in called["content"][0]["text"]
