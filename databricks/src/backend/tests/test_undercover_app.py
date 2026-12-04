from starlette.testclient import TestClient

from apps.undercover import main
from backend.tests.signin import as_handler

ACCEPT = "application/json, text/event-stream"


def test_the_api_and_the_context_layer_answer_in_one_app():
    with TestClient(main.app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        assert client.get("/api/me", headers=as_handler()).json()["handler_id"] == (
            "HND-01"
        )
        listed = client.post(
            "/context/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"accept": ACCEPT, "host": "undercover-1.aws.databricksapps.com"},
        )
    assert listed.status_code == 200, listed.text
    tools = [tool["name"] for tool in listed.json()["result"]["tools"]]
    assert "lookup_term" in tools
