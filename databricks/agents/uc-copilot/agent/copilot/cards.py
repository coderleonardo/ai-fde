"""Recording each step of the Copilot's work as a card in the sidebar: started as
working, then done, refused or failed, with what was asked and what came back."""

import json
from collections.abc import Callable
from typing import cast

from langchain_core.messages import ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

from agent import steps
from agent.copilot import app_api
from agent.copilot.tools import KINDS, CopilotContext, main_input
from agent.refusals import Refusal


def start(context: CopilotContext, kind: str, tool: str, what: str, asked: str) -> int:
    """Show a card as working, and return its id."""
    card = {"kind": kind, "tool": tool, "input": what, "detail": asked}
    step = app_api.record_step(
        context.sign_in, context.conversation_id, context.turn_id, card
    )
    return step["step_id"]


def end(
    context: CopilotContext, step_id: int, state: str, detail: str, reason: str | None
) -> None:
    end_ = {"state": state, "detail": detail, "reason": reason}
    app_api.finish_step(context.sign_in, context.conversation_id, step_id, end_)


def came_back(call_name: str, result: ToolMessage | Command) -> str:
    """What a tool gave back, for its card: a context layer answer names its files
    and their sources."""
    if isinstance(result, Command):
        return "Asked the handler to confirm"
    if KINDS[call_name] == "context" and isinstance(result.artifact, dict):
        found = steps.files(call_name, result.artifact)
        sources = "; ".join(f"{f['file']}, from {f['source']}" for f in found)
        return f"From {sources}\n{result.text}"
    return result.text


def record(
    request: ToolCallRequest,
    execute: Callable[[ToolCallRequest], ToolMessage | Command],
) -> ToolMessage | Command:
    """Run one tool call as a card. A refusal goes to the model as an error with the
    reason, so the turn goes on; any other error fails the card and the turn."""
    context = cast(CopilotContext, request.runtime.context)
    call = request.tool_call
    asked = f"Asked: {json.dumps(call['args'])}"
    step_id = start(
        context, KINDS[call["name"]], call["name"], main_input(call["args"]), asked
    )
    try:
        result = execute(request)
    except Refusal as refused:
        end(context, step_id, "refused", asked, str(refused))
        return ToolMessage(
            str(refused), name=call["name"], tool_call_id=call["id"], status="error"
        )
    except Exception as failure:
        end(context, step_id, "failed", asked, f"{type(failure).__name__}: {failure}")
        raise
    end(context, step_id, "done", f"{asked}\n{came_back(call['name'], result)}", None)
    return result
