"""The undercover Databricks App: the backend's API and the built dashboard, with the
context layer's MCP server at /context/mcp, in one process.

Starlette runs only the parent's lifespan, so this one opens both: the backend's,
which seeds Lakebase as the app's own identity, and the MCP server's session manager.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.routing import Mount

from backend.main import app as backend
from context.server import BEHIND_THE_PROXY, build_server

context = build_server(BEHIND_THE_PROXY)


@asynccontextmanager
async def lifespan(_: Starlette) -> AsyncIterator[None]:
    async with backend.router.lifespan_context(backend), context.session_manager.run():
        yield


app = Starlette(
    routes=[
        Mount("/context", app=context.streamable_http_app()),
        Mount("/", app=backend),
    ],
    lifespan=lifespan,
)
