"""The claim agent's tools: the app with its key, and the context layer over MCP,
each through Databricks' proxy as whoever runs the code."""

import json
from typing import Any

from agent import api, mcp_calls
from on_databricks import app_auth


class DirectRoute:
    """The app's operations through api.py, and the context layer at its address."""

    def __init__(self, context_url: str) -> None:
        self.context_url = context_url

    def get_claim(self, claim_id: str) -> dict:
        return api.get_claim(claim_id)

    def get_policy(self, policy_id: str) -> dict:
        return api.get_policy(policy_id)

    def get_customer(self, customer_id: str) -> dict:
        return api.get_customer(customer_id)

    def calculate_payout(self, claim_id: str, body: dict) -> dict:
        return api.calculate_payout(claim_id, body)

    def record_decision(self, claim_id: str, body: dict) -> dict:
        return api.record_decision(claim_id, body)

    def pay_claim(self, claim_id: str, amount: float) -> dict:
        return api.pay_claim(claim_id, amount)

    def look_up(self, operation: str, arguments: dict[str, Any]) -> dict:
        return json.loads(
            mcp_calls.call(self.context_url, operation, arguments, app_auth.headers())
        )

    def tool_name(self, tool: str) -> str:
        return tool
