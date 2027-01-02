import asyncio
from collections.abc import AsyncIterator

import httpx2
import pytest
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import MCPServer

from mcp_common import create_app, digest, make_id


def named(name: str) -> MCPServer:
    server = MCPServer(name)

    @server.tool()
    def who() -> str:
        """Says its name."""
        return name

    return server


@pytest.fixture
async def url() -> AsyncIterator[str]:
    app = create_app({"one": named("first"), "two": named("second")}, "secret")
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    await task


async def test_several_services_in_one_process(url: str) -> None:
    for slug, name in (("one", "first"), ("two", "second")):
        async with (
            httpx2.AsyncClient(headers={"Authorization": "Bearer secret"}) as http,
            Client(streamable_http_client(f"{url}/{slug}/mcp", http_client=http)) as client,
        ):
            result = await client.call_tool("who", {})
        assert result.content[0].text == name  # type: ignore[union-attr]


async def test_only_health_is_open(url: str) -> None:
    async with httpx2.AsyncClient() as http:
        assert (await http.get(f"{url}/healthz")).status_code == 200
        for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "secret"}):
            assert (await http.post(f"{url}/one/mcp", headers=headers, json={})).status_code == 401


def test_a_token_is_required() -> None:
    with pytest.raises(ValueError, match="MCP_AUTH_TOKEN"):
        create_app({}, "")


def test_ids_are_stable() -> None:
    assert make_id("ride", "k") == make_id("ride", "k") != make_id("ride", "l")
    assert digest("a", "b") == digest("a", "b") != digest("ab")
