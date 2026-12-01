"""The UnderCover Agent as an AgentCore app, the same on a laptop and on AgentCore
Runtime: one entrypoint, each payload naming its operation.

Each operation answers at once and works on a thread of its own, registered with the
app as an async task, so its ping says HealthyBusy, and a Runtime session lasts, while
any work is going. Nothing happens at import or as the app starts.
"""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from threading import Thread

from bedrock_agentcore import BedrockAgentCoreApp, RequestContext
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from agent import api, operations, readiness, tracing


@asynccontextmanager
async def lifespan(_: BedrockAgentCoreApp) -> AsyncIterator[None]:
    """Send any traces still waiting to Langfuse as the app stops."""
    yield
    tracing.flush()


app = BedrockAgentCoreApp(lifespan=lifespan)
HEALTH = {"operation": "health"}  # the one payload that needs no key


def require_key(context: RequestContext) -> None:
    """Refuse a request without the agent's key, off Runtime. On Runtime, AWS checks
    the caller may invoke the runtime before a request gets here."""
    if readiness.on_runtime():
        return
    sent = (context.request_headers or {}).get("Authorization", "")
    if not secrets.compare_digest(sent, f"Bearer {api.api_key()}"):
        raise HTTPException(401, "The agent's key is missing or wrong")


def in_background(name: str, work: operations.Work) -> None:
    """Run some work on a thread of its own, registered with the app until it ends,
    however it ends."""
    task = app.add_async_task(name)

    def run() -> None:
        try:
            work()
        finally:
            app.complete_async_task(task)

    Thread(target=run, name=name).start()


@app.entrypoint
def invoke(payload: dict, context: RequestContext) -> dict:
    """Take a payload naming an operation: answer a health check, or take the work
    and answer at once, or say why not."""
    readiness.ready()
    if payload != HEALTH:
        require_key(context)
    try:
        operation = operations.PAYLOAD.validate_python(payload)
    except ValidationError as wrong:
        raise HTTPException(400, str(wrong)) from wrong
    if isinstance(operation, operations.Health):
        return {"healthy": True}
    try:
        work = operations.take(operation)
    except operations.Refused as refusal:
        return {"refused": str(refusal)}
    in_background(operation.operation, work)
    return {"accepted": True}
