"""Calls tools of a server in memory, for the tests of the servers."""

from typing import Any

from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import Tool


class Caller:
    def __init__(self, server: MCPServer) -> None:
        self.server = server

    async def __call__(self, tool: str, **arguments: Any) -> dict[str, Any]:
        async with Client(self.server) as client:
            result = await client.call_tool(tool, arguments)
        if result.is_error:
            raise AssertionError(result.content)
        return dict(result.structured_content or {})

    async def fails(self, tool: str, **arguments: Any) -> str:
        """The text of the error, which the model reads."""
        async with Client(self.server) as client:
            result = await client.call_tool(tool, arguments)
        if not result.is_error:
            raise AssertionError(result.content)
        return str(getattr(result.content[0], "text", ""))

    async def check_contract(self, *, reading: set[str], writing: set[str]) -> None:
        """Every tool is described, and one that changes something takes an idempotency key."""
        async with Client(self.server) as client:
            tools: dict[str, Tool] = {tool.name: tool for tool in (await client.list_tools()).tools}
        hinted = {
            name for name, tool in tools.items() if tool.annotations and tool.annotations.read_only_hint
        }
        if hinted != reading or set(tools) - hinted != writing:
            raise AssertionError(f"reading: {hinted}, writing: {set(tools) - hinted}")
        for name, tool in tools.items():
            if not tool.description:
                raise AssertionError(f"{name} has no description")
            if name in writing and "idempotency_key" not in tool.input_schema["required"]:
                raise AssertionError(f"{name} takes no idempotency key")
