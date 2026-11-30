"""How the claim agent's tools reach the app and the context layer: through the
AgentCore Gateway when UNDERCOVER_GATEWAY_URL is set, or directly."""

import os
from typing import Any, Protocol, runtime_checkable

from agent.direct import DirectRoute
from agent.gateway import GatewayRoute

DEFAULT_CONTEXT = "http://127.0.0.1:8006/mcp"


@runtime_checkable
class Route(Protocol):
    """The model's operations on the app, and the context layer's tools."""

    def get_claim(self, claim_id: str) -> dict: ...
    def get_policy(self, policy_id: str) -> dict: ...
    def get_customer(self, customer_id: str) -> dict: ...
    def calculate_payout(self, claim_id: str, body: dict) -> dict: ...
    def record_decision(self, claim_id: str, body: dict) -> dict: ...
    def pay_claim(self, claim_id: str, amount: float) -> dict: ...
    def look_up(self, operation: str, arguments: dict[str, Any]) -> dict: ...
    def tool_name(self, tool: str) -> str: ...


def current() -> Route:
    """The route the settings choose, read when a claim graph is built."""
    gateway = os.getenv("UNDERCOVER_GATEWAY_URL")
    if gateway:
        return GatewayRoute(gateway)
    return DirectRoute(os.getenv("UNDERCOVER_CONTEXT", DEFAULT_CONTEXT))
