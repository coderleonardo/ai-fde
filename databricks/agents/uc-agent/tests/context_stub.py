"""A stand-in for the context layer's server, which the agent's tests never reach
over HTTP: each tool is answered by the context layer's own function, in process."""

import json
from typing import Any

from mcp.server.fastmcp.exceptions import ToolError

from agent.refusals import ToolRefused
from context import files


def answer(name: str, arguments: dict[str, Any]) -> str:
    """The context layer's answer to one tool call, or its refusal."""
    try:
        return json.dumps(getattr(files, name)(**arguments))
    except ToolError as error:
        raise ToolRefused(str(error)) from error


def call(url: str, name: str, arguments: dict[str, Any], auth: Any) -> str:
    """Answers mcp_calls.call for the context layer's address."""
    return answer(name, arguments)
