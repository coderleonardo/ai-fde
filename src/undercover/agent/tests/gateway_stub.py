"""A stand-in for the AgentCore Gateway, which tests never reach.

It answers each tool the way the Gateway does, named <target>___<operation>: the
app's operations from the backend in this process, with the agent's key, and the
context layer's from canned answers. Any tool it's told to deny raises McpError, as
the Gateway's Policy does.
"""

import json
from typing import Any

from agent.refusals import ToolRefused
from backend.main import app
from backend.tests.signin import as_agent
from fastapi.testclient import TestClient
from mcp.shared.exceptions import McpError
from mcp.types import ErrorData

LOOKUP = {
    "term": "Unattended",
    "file": "glossary.yaml",
    "source": {"system": "The policy wording", "owner": "Legal", "reviewed": "2026"},
}


def app_request(operation: str, arguments: dict) -> tuple[str, str, dict | None]:
    """The app's route behind one of the Gateway's tools on the app's target."""
    claim = f"/api/claims/{arguments.pop('claim_id', '')}"
    return {
        "get_claim": ("GET", claim, None),
        "get_policy": ("GET", f"/api/policies/{arguments.get('policy_id')}", None),
        "get_customer": ("GET", f"/api/customers/{arguments.get('customer_id')}", None),
        "calculate_payout": ("POST", f"{claim}/payout", arguments),
        "record_decision": ("POST", f"{claim}/decision", arguments),
        "pay_claim": ("POST", f"{claim}/pay", arguments),
    }[operation]


class StandInGateway:
    """Answers mcp_calls.call for the Gateway's address, keeping every tool called."""

    def __init__(self) -> None:
        self.called: list[str] = []
        self.denied: set[str] = set()

    def call(self, url: str, name: str, arguments: dict[str, Any], auth: Any) -> str:
        self.called.append(name)
        if name in self.denied:
            message = f"Tool Execution Denied: {name} is forbidden by a policy"
            raise McpError(ErrorData(code=-32002, message=message))
        target, operation = name.split("___")
        if target == "undercover-context":
            return json.dumps(LOOKUP)
        method, path, body = app_request(operation, dict(arguments))
        response = TestClient(app).request(method, path, json=body, headers=as_agent())
        if response.is_error:
            raise ToolRefused(response.text)
        return response.text
