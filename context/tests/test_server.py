import json

from context import server

ACCEPT = "application/json, text/event-stream"


def function_url_event(body: dict) -> dict:
    """An MCP request as a Lambda Function URL hands it over, in payload format 2.0."""
    host = "abc.lambda-url.us-east-1.on.aws"
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": "/mcp",
        "rawQueryString": "",
        "headers": {"host": host, "accept": ACCEPT, "content-type": "application/json"},
        "requestContext": {
            "accountId": "123456789012",
            "apiId": "abc",
            "domainName": host,
            "domainPrefix": "abc",
            "http": {
                "method": "POST",
                "path": "/mcp",
                "protocol": "HTTP/1.1",
                "sourceIp": "203.0.113.1",
                "userAgent": "test",
            },
            "requestId": "id",
            "routeKey": "$default",
            "stage": "$default",
            "time": "29/Nov/2026:10:00:00 +0000",
            "timeEpoch": 1795000000000,
        },
        "body": json.dumps(body),
        "isBase64Encoded": False,
    }


def rpc(method: str, params: dict) -> dict:
    """One MCP request, answered by the handler as on Lambda."""
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    response = server.handler(function_url_event(request), None)
    assert response["statusCode"] == 200, response
    return json.loads(response["body"])["result"]


def test_the_handler_answers_twice_in_one_process():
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
