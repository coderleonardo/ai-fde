"""The undercover Databricks App: the backend's API and the built dashboard, with the
context layer's MCP server at /context/mcp, in one process.

On the laptop (`databricks apps run-local`) the folder's .env wins over app.yaml. At
startup the app fetches the settings app.yaml keeps in a secret scope. Starlette runs
only the parent's lifespan, so this one opens both the backend's, which seeds Lakebase
as the app's own identity, and the MCP server's session manager.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from on_databricks import local, secrets

local.use_dotenv(Path(__file__).parent)

from starlette.applications import Starlette  # noqa: E402
from starlette.routing import Mount  # noqa: E402

from backend.main import app as backend  # noqa: E402  after .env, as it reads settings
from context.server import BEHIND_THE_PROXY, build_server  # noqa: E402

context = build_server(BEHIND_THE_PROXY)


@asynccontextmanager
async def lifespan(_: Starlette) -> AsyncIterator[None]:
    secrets.fetch_missing()
    async with backend.router.lifespan_context(backend), context.session_manager.run():
        yield


app = Starlette(
    routes=[
        Mount("/context", app=context.streamable_http_app()),
        Mount("/", app=backend),
    ],
    lifespan=lifespan,
)


if __name__ == "__main__":
    import os

    import uvicorn

    port = int(os.getenv("DATABRICKS_APP_PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)  # noqa: S104  the app's proxy is in front
