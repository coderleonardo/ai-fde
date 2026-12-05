"""The UnderCover Agent as an Agent Bricks app: Databricks' DurableAgentServer, whose
invocations each carry a payload naming an operation.

Each operation answers at once, {"accepted": true} or {"refused": "<reason>"}, and the
work goes on in the background, telling the app every minute it still works. Every
invocation needs the agent's key in X-API-Key, since Databricks' proxy lets in any
caller with CAN_USE on the app. No @app.recover is registered: each invocation only
takes the work and answers at once, so a stale one fails rather than start the work
twice, and the app counts work it hasn't heard of for five minutes stopped. Nothing
happens at import.
"""

import asyncio
import secrets
from collections.abc import Awaitable, Callable

from databricks_agentkit import DurableAgentServer, InvocationContext
from databricks_agentkit.langgraph import configure_tracing
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from agent import operations, readiness
from agent.background import in_background

INVOCATIONS = "/api/invocations"


def what_is_wrong(wrong: ValidationError) -> str:
    """What's wrong with a payload, without repeating what it held: a Copilot payload
    carries a hand-over."""
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in wrong.errors(include_input=False, include_url=False)
    )


def answer(payload: object) -> dict:
    """Get ready, then take a payload's work, or say why not. A payload that is wrong
    raises ValueError, and the invocation fails with what is wrong."""
    readiness.ready()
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
    """One invocation: the operation is checked and taken on a thread of its own,
    since the agent's code is synchronous."""
    del context
    return await asyncio.to_thread(answer, payload)


async def require_key(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Refuse an invocation without the agent's key. Without a key of its own, the
    agent refuses every invocation."""
    if request.url.path.startswith(INVOCATIONS):
        expected = await asyncio.to_thread(readiness.key)
        sent = request.headers.get("X-API-Key", "")
        if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
            return JSONResponse({"detail": "The agent's key is missing or wrong"}, 401)
    return await call_next(request)


def build() -> DurableAgentServer:
    """The app, with MLflow tracing on when the deployment names an experiment."""
    configure_tracing()
    app = DurableAgentServer()
    app.invoke(invoke)
    app.middleware("http")(require_key)
    return app
