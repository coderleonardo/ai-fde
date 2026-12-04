"""The UnderCover Copilot as an Agent Bricks app of its own: Databricks'
DurableAgentServer, whose invocations each carry a payload naming an operation.

It asks for no key: everything it does carries the handler's hand-over, which the app
checks on every call. Each turn answers at once and goes on in the background. No
@app.recover is registered: each invocation only takes the work and answers at once, so
a stale one fails rather than start the work twice, and the app counts work it hasn't
heard of for five minutes stopped. Nothing happens at import.
"""

import asyncio
from functools import cache
from threading import Lock

from databricks_agentkit import DurableAgentServer, InvocationContext
from databricks_agentkit.langgraph import configure_tracing
from pydantic import ValidationError

from agent import readiness
from agent.agentbricks import what_is_wrong
from agent.background import in_background
from agent.copilot import operations, turns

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


def answer(payload: object) -> dict:
    """Take a turn or an answer to a confirmation and answer at once, or say why
    not."""
    ready()
    try:
        operation = operations.PAYLOAD.validate_python(payload)
    except ValidationError as wrong:
        raise ValueError(what_is_wrong(wrong)) from None
    if isinstance(operation, operations.Health):
        return {"healthy": True}
    try:
        work = operations.take(operation)
    except operations.Refused as refusal:
        return {"refused": str(refusal)}
    in_background(operation.operation, work)
    return {"accepted": True}


async def invoke(payload: object, context: InvocationContext) -> dict:
    del context
    return await asyncio.to_thread(answer, payload)


def build() -> DurableAgentServer:
    """The app, with MLflow tracing on when the deployment names an experiment."""
    configure_tracing()
    app = DurableAgentServer()
    app.invoke(invoke)
    return app
