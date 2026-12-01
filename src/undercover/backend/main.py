"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from mangum import Mangum

from backend import (
    agent_api,
    auth,
    claims,
    configuration,
    conversations,
    dashboard,
    evaluations,
    payouts,
    records,
    rounds,
    runs,
    seed,
    send_backs,
    settings,
    usage,
    work,
)
from backend.db import engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Create and seed the database at startup, before requests can race to.

    Lambda runs the app with this hook off, so nothing seeds the database there.
    """
    seed.create(engine())
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(records.router)
app.include_router(claims.router)
app.include_router(send_backs.router)
app.include_router(runs.router)
app.include_router(payouts.router)
app.include_router(usage.router)
app.include_router(evaluations.router)
app.include_router(settings.router)
app.include_router(configuration.router)
app.include_router(rounds.router)
app.include_router(agent_api.router)
app.include_router(work.router)
app.include_router(conversations.router)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


dashboard.mount(app)
# The app on AWS Lambda, behind a Function URL.
handler = Mangum(app, lifespan="off")
