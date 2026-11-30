"""UnderCover's context layer as an MCP server: on the laptop, and on Lambda behind
a Function URL with AWS IAM auth, where the AgentCore Gateway reaches it."""

from typing import Any

from mangum import Mangum
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from context import files

PORT = 8006
# On Lambda the Function URL's IAM auth guards the server, whose host isn't 127.0.0.1
ON_LAMBDA = TransportSecuritySettings(enable_dns_rebinding_protection=False)


def build_server(security: TransportSecuritySettings | None) -> FastMCP:
    """The server, stateless with JSON answers, with every tool read-only."""
    server = FastMCP(
        "UnderCover context layer",
        port=PORT,
        stateless_http=True,
        json_response=True,
        transport_security=security,
    )
    for tool in files.TOOLS:
        server.add_tool(tool, annotations=ToolAnnotations(readOnlyHint=True))
    return server


def handler(event: dict, context: Any) -> dict:
    """The context layer on Lambda.

    Mangum runs the app's startup and shutdown around every request, and a server's
    session manager runs only once, so each request gets a server of its own. The
    files were read once, at import.
    """
    app = build_server(ON_LAMBDA).streamable_http_app()
    return Mangum(app, lifespan="auto")(event, context)
