"""The UnderCover Copilot as an AgentCore app of its own, the same on a laptop and on
AgentCore Runtime: one entrypoint, each payload naming its operation.

It asks for no key: everything it does carries the handler's sign-in, which the app
checks on every call. Each turn answers at once and goes on as an async task, so a
Runtime session lasts as long as the turn. Nothing happens at import.
"""

from functools import cache
from threading import Lock

from bedrock_agentcore import BedrockAgentCoreApp
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from agent import readiness
from agent.background import in_background
from agent.copilot import operations, turns

app = BedrockAgentCoreApp()
# The Copilot never fetches, holds or sends the agent's key.
NEVER_FETCHED = frozenset({"UNDERCOVER_API_KEY"})
getting_ready = Lock()


@cache
def get_ready() -> None:
    readiness.prepare(NEVER_FETCHED)
    turns.instructions()


def ready() -> None:
    """Get ready once, on the first request. A failure raises, and the next request
    tries again."""
    with getting_ready:
        get_ready()


def what_is_wrong(wrong: ValidationError) -> str:
    """What's wrong with a payload, without repeating what it held: a payload carries
    a sign-in."""
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in wrong.errors(include_input=False, include_url=False)
    )


@app.entrypoint
def invoke(payload: dict) -> dict:
    """Take a payload naming an operation: answer a health check, or take a turn or
    an answer to a confirmation and answer at once, or say why not."""
    ready()
    try:
        operation = operations.PAYLOAD.validate_python(payload)
    except ValidationError as wrong:
        raise HTTPException(400, what_is_wrong(wrong)) from wrong
    if isinstance(operation, operations.Health):
        return {"healthy": True}
    try:
        work = operations.take(operation)
    except operations.Refused as refusal:
        return {"refused": str(refusal)}
    in_background(app, operation.operation, work)
    return {"accepted": True}
