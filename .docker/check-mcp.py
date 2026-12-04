"""Verify local MCP endpoints from inside the development container.

Run ``/opt/mcp/bin/python .docker/check-mcp.py`` once the services are running.
"""

import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    """Connect to each local service, initialize its session, and check that it exposes tools."""
    for name, url in (
        ("serena", "http://127.0.0.1:8765/mcp"),
        ("agentic-memory", "http://127.0.0.1:8766/mcp"),
        ("agent-mail", "http://127.0.0.1:8767/mcp/"),
        ("caut-usage", "http://127.0.0.1:8768/mcp"),
    ):
        async with streamable_http_client(url) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                assert tools.tools, f"{name} returned no tools"
                print(f"{name}: initialized, {len(tools.tools)} tools")


asyncio.run(main())
