"""Recording each of the model's tool calls and its outcome as steps on the claim."""

import json
from collections.abc import Callable
from typing import cast

from langchain_core.messages import ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

from agent import api
from agent.catalog import SYSTEMS
from agent.refusals import GatewayRefused, Refusal
from agent.tools import ClaimContext

RESULT_LENGTH = 120
REFUSED_BY = {
    "app": "Refused by the app",
    "context": "Refused by the context layer",
    "memory": "Refused by the memory",
}


def refused_by(tool: str, refusal: Refusal) -> str:
    """Whose refusal it was: the Gateway's own, or the system behind the tool's."""
    if isinstance(refusal, GatewayRefused):
        return "Refused by the Gateway"
    return REFUSED_BY[SYSTEMS[tool]]


def record(
    request: ToolCallRequest,
    execute: Callable[[ToolCallRequest], ToolMessage | Command],
) -> ToolMessage | Command:
    """Run one tool call, recording it under the route's name for it, and its
    outcome. A refusal goes to the model as an error, so the claim's work goes on;
    any other error stops the claim."""
    context = cast(ClaimContext, request.runtime.context)
    call = request.tool_call
    name = context.route.tool_name(call["name"])
    api.record_step(context.claim_id, f"Calling {name}({json.dumps(call['args'])})")
    try:
        result = execute(request)
    except Refusal as refusal:
        api.record_step(
            context.claim_id, f"{refused_by(call['name'], refusal)}: {refusal}"
        )
        return ToolMessage(
            str(refusal), name=call["name"], tool_call_id=call["id"], status="error"
        )
    if isinstance(result, ToolMessage):
        api.record_step(
            context.claim_id, f"{name} returned: {result.text[:RESULT_LENGTH]}"
        )
    return result
