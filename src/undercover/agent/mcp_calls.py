"""Calling one tool on an MCP server, over streamable HTTP, from synchronous code."""

import asyncio
from typing import Any

import httpx
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.sessions import StreamableHttpConnection
from mcp.types import TextContent

from agent.refusals import ToolRefused

SERVER = "server"


async def call_async(
    url: str, name: str, arguments: dict[str, Any], auth: httpx.Auth | None
) -> str:
    """Call a tool in a session of its own and return its text, or raise ToolRefused."""
    connection = StreamableHttpConnection(transport="streamable_http", url=url)
    if auth:
        connection["auth"] = auth
    client = MultiServerMCPClient({SERVER: connection})
    async with client.session(SERVER) as session:
        result = await session.call_tool(name, arguments)
    text = "\n".join(b.text for b in result.content if isinstance(b, TextContent))
    if result.isError:
        raise ToolRefused(text)
    return text


def call(
    url: str, name: str, arguments: dict[str, Any], auth: httpx.Auth | None
) -> str:
    """Call a tool and return its text.

    Each call runs on a loop of its own, which it closes without touching the
    thread's: asyncio.run would leave the main thread with no loop, which Mangum
    needs.
    """
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(call_async(url, name, arguments, auth))
    finally:
        loop.close()
