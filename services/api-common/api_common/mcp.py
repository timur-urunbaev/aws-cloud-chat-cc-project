"""The client side of MCP: used by registry-api to list tools and by chat-api to call them."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp_types import CallToolResult, TextContent
from mcp_types import Tool as ToolInfo

from api_common.config import ApiSettings

TOKEN_TTL_SECONDS = 300
MAX_TOOLS = 100


class MCPTokens:
    """Tokens of the servers, by `mcp_servers.auth_secret`."""

    def __init__(self, settings: ApiSettings, secrets: Any = None) -> None:
        self.prefix = settings.mcp_token_prefix
        self.local = settings.mcp_auth_token.get_secret_value()
        self.secrets = secrets
        self.cache: dict[str, tuple[float, str]] = {}

    async def get(self, secret: str) -> str:
        if not self.prefix:
            return self.local
        read_at, token = self.cache.get(secret, (float("-inf"), ""))
        if time.monotonic() - read_at > TOKEN_TTL_SECONDS:
            token = await asyncio.to_thread(self.read, self.prefix + secret)
            self.cache[secret] = (time.monotonic(), token)
        return token

    def read(self, name: str) -> str:
        if self.secrets is None:
            import boto3  # noqa: PLC0415 - slow to import and not needed locally

            self.secrets = boto3.client("secretsmanager")
        return str(self.secrets.get_secret_value(SecretId=name)["SecretString"])


class MCPClient:
    """Opens a connection for each use: the servers are stateless and may be replaced at any time."""

    def __init__(self, tokens: MCPTokens, timeout_seconds: float = 5) -> None:
        self.tokens = tokens
        self.timeout_seconds = timeout_seconds

    @asynccontextmanager
    async def connect(self, url: str, auth_secret: str | None) -> AsyncIterator[Client]:
        headers = {"Authorization": f"Bearer {await self.tokens.get(auth_secret)}"} if auth_secret else {}
        # Redirects are not followed: they could lead to an address nobody has checked.
        async with (
            httpx2.AsyncClient(headers=headers, timeout=self.timeout_seconds) as http,
            Client(streamable_http_client(url, http_client=http), cache=None) as client,
        ):
            yield client

    async def list_tools(self, url: str, auth_secret: str | None) -> list[ToolInfo]:
        """Raises TimeoutError or what the connection raises."""
        async with asyncio.timeout(self.timeout_seconds), self.connect(url, auth_secret) as client:
            tools: list[ToolInfo] = []
            cursor = None
            while len(tools) < MAX_TOOLS:
                page = await client.list_tools(cursor=cursor)
                tools += page.tools
                if not (cursor := page.next_cursor):
                    break
            return tools[:MAX_TOOLS]

    async def call_tool(
        self, url: str, auth_secret: str | None, name: str, arguments: dict[str, Any]
    ) -> CallToolResult:
        """Raises TimeoutError or what the connection raises. A tool that failed has `is_error`."""
        async with asyncio.timeout(self.timeout_seconds), self.connect(url, auth_secret) as client:
            return await client.call_tool(name, arguments)


def result_text(result: CallToolResult) -> str:
    """What the model reads. Images and other content are left out."""
    if result.structured_content is not None:
        return json.dumps(result.structured_content, ensure_ascii=False)
    return "\n".join(block.text for block in result.content if isinstance(block, TextContent))
