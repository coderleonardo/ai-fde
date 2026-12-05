"""Recording the claim agent's work as typed steps on the claim: each tool call, each
lookup in the context layer with where it came from, each search of memory and save
to it, and each refusal with whose it was."""

import json
from collections.abc import Callable
from typing import Any, cast

from langchain_core.messages import ToolCall, ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

from agent import api
from agent.catalog import SYSTEMS
from agent.refusals import GatewayRefused, Refusal
from agent.tools import ClaimContext

RESULT_LENGTH = 120
DOCUMENTS = {"wording": "Policy wording", "manual": "Claims manual"}


def looked_up(tool: str, arguments: dict[str, Any], answer: dict) -> str:  # noqa: PLR0911  one line for each tool
    """What a lookup in the context layer was, in the dashboard's words."""
    match tool:
        case "lookup_term":
            return f"The term {arguments['term']}"
        case "describe_fields":
            return f"The fields of a {arguments['record'].replace('_', ' ')}"
        case "get_plan":
            return f"The {arguments['plan']} plan"
        case "get_claim_rules":
            return "The claim rules"
        case "search_reference_data":
            return f'Reference data on "{arguments["query"]}"'
        case "search_documents":
            return f'The documents on "{arguments["query"]}"'
        case _:
            return f"{DOCUMENTS[arguments['document']]} {answer['title']}"


def files(tool: str, answer: dict) -> list[dict]:
    """The files an answer came from, each with its source, once each: a search of
    the documents names the file of each section it found."""
    found = answer["sections"] if tool == "search_documents" else [answer]
    unique = {item["file"]: item["source"] for item in found}
    return [{"file": file, "source": source} for file, source in unique.items()]


def lookup(claim_id: str, tool: str, arguments: dict[str, Any], answer: dict) -> None:
    what = looked_up(tool, arguments, answer)
    detail = {"tool": tool, "looked_up": what, "files": files(tool, answer)}
    api.record_step(claim_id, "lookup", what, detail)


def memory_search(claim_id: str, query: str, found: list[str]) -> None:
    detail = {"query": query, "found": found}
    api.record_step(claim_id, "memory_search", f'Searched memory for "{query}"', detail)


def memory_save(claim_id: str, saved: list[str]) -> None:
    text = "Saved the claim and the decision to memory"
    api.record_step(claim_id, "memory_save", text, {"saved": saved})


def refusal(claim_id: str, tool: str, refused: Refusal) -> None:
    """A refusal, labeled with whose it was: the Gateway's own, or the system's
    behind the tool."""
    by = "gateway" if isinstance(refused, GatewayRefused) else SYSTEMS[tool]
    api.record_step(claim_id, "refusal", str(refused), {"by": by, "tool": tool})


def outcome(claim_id: str, name: str, call: ToolCall, result: ToolMessage) -> None:
    """A tool's answer, as a step of its own kind."""
    system = SYSTEMS[call["name"]]
    if system == "context":
        lookup(claim_id, call["name"], call["args"], result.artifact)
    elif system == "memory":
        memory_search(claim_id, call["args"]["query"], result.artifact)
    else:
        api.record_note(claim_id, f"{name} returned: {result.text[:RESULT_LENGTH]}")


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
    detail = {"tool": name, "arguments": call["args"]}
    text = f"Called {name}({json.dumps(call['args'])})"
    api.record_step(context.claim_id, "tool_call", text, detail)
    try:
        result = execute(request)
    except Refusal as refused:
        refusal(context.claim_id, call["name"], refused)
        return ToolMessage(
            str(refused), name=call["name"], tool_call_id=call["id"], status="error"
        )
    if isinstance(result, ToolMessage):
        outcome(context.claim_id, name, call, result)
    return result
