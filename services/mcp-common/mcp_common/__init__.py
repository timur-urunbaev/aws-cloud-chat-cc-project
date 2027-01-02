"""What the mock MCP servers share: the web application, fixtures and ids."""

import contextlib
import hashlib
import hmac
import json
import os
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import Annotated, Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from pydantic import Field
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import BaseRoute, Route
from starlette.types import ASGIApp, Receive, Scope, Send

ROOT = Path(__file__).resolve().parents[3]

# Only hints: the policy that counts is in the registry.
READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True)

Key = Annotated[str, Field(min_length=8, max_length=100)]  # idempotency_key


def fixture(name: str) -> Any:
    """Reads fixtures/tashkent/<name>.json. In the image FIXTURES_DIR says where they are."""
    folder = Path(os.environ.get("FIXTURES_DIR", ROOT / "fixtures"))
    return json.loads((folder / "tashkent" / f"{name}.json").read_text(encoding="utf-8"))


def digest(*parts: str) -> int:
    """A number that is always the same for the same input."""
    return int.from_bytes(hashlib.sha256("\n".join(parts).encode()).digest()[:8])


def make_id(prefix: str, idempotency_key: str) -> str:
    """A repeated request gets the same id, although nothing is stored."""
    return f"{prefix}-{hashlib.sha256(idempotency_key.encode()).hexdigest()[:12]}"


class RequireToken:
    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self.expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] != "/healthz":
            sent = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(sent, self.expected):
                await PlainTextResponse("Unauthorized", 401)(scope, receive, send)
                return
        await self.app(scope, receive, send)


async def healthz(_: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


def create_app(servers: Mapping[str, MCPServer], token: str) -> ASGIApp:
    """Each server answers at /<slug>/mcp, without sessions, so any task can take any request."""
    if not token:
        raise ValueError("MCP_AUTH_TOKEN is empty")
    apps = [
        server.streamable_http_app(
            streamable_http_path=f"/{slug}/mcp",
            stateless_http=True,
            json_response=True,
            # Protects servers on a laptop from web pages. Here the token does that.
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )
        for slug, server in servers.items()
    ]
    routes: list[BaseRoute] = [Route("/healthz", healthz), *(route for app in apps for route in app.routes)]

    @contextlib.asynccontextmanager
    async def lifespan(_: Starlette) -> AsyncIterator[None]:
        async with contextlib.AsyncExitStack() as stack:
            for app in apps:
                await stack.enter_async_context(app.router.lifespan_context(app))
            yield

    return RequireToken(Starlette(routes=routes, lifespan=lifespan), token)


def serve(servers: Mapping[str, MCPServer]) -> None:
    uvicorn.run(
        create_app(servers, os.environ.get("MCP_AUTH_TOKEN", "")),
        host="0.0.0.0",  # noqa: S104 - in a container behind a security group
        port=int(os.environ.get("PORT", "8080")),
        access_log=False,
        timeout_graceful_shutdown=10,
    )
