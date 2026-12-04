"""How the claim agent's tools reach the app and the context layer: directly, the app
through its API and the context layer at the app's /context/mcp."""

import os
from typing import Any, Protocol, runtime_checkable

from agent import api
from agent.direct import DirectRoute

CONTEXT_PATH = "/context/mcp"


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
    return DirectRoute(context_url())


def context_url() -> str:
    """The context layer: UNDERCOVER_CONTEXT, or /context/mcp on the app."""
    return os.getenv("UNDERCOVER_CONTEXT") or api.base_url() + CONTEXT_PATH
