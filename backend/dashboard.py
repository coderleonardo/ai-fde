"""Serving the dashboard's build from the backend, as on Lambda or a web server.

`npm run build` writes the build to dashboard/dist. Without it, as under
`npm run dev`, nothing is served here and Vite serves the dashboard.
"""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.status import HTTP_404_NOT_FOUND
from starlette.types import Scope

BUILD = Path(__file__).resolve().parent.parent / "dashboard" / "dist"


class Dashboard(StaticFiles):
    """The build's files at their own paths, and index.html for any other page, so
    a page loads on a refresh. A path under /api/ that no route has stays a 404."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as missing:
            if (
                missing.status_code != HTTP_404_NOT_FOUND
                or path.split("/", maxsplit=1)[0] == "api"
            ):
                raise
            return await super().get_response("index.html", scope)


def mount(app: FastAPI) -> None:
    """Serve the build at /, behind every route, when there is one."""
    if BUILD.is_dir():
        app.mount("/", Dashboard(directory=BUILD, html=True), name="dashboard")
