"""UnderCover's context layer as an MCP server: on the laptop, and inside the undercover
app on Databricks, behind the proxy that lets only signed-in callers through."""

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from context import files

PORT = 8006
# On Databricks the proxy guards the server, whose host isn't 127.0.0.1
BEHIND_THE_PROXY = TransportSecuritySettings(enable_dns_rebinding_protection=False)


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
