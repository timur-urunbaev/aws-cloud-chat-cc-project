"""Real Postgres and Valkey in containers, shared by the whole run."""

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from api_common.dev_token import dev_token
from mcp_types import Tool, ToolAnnotations
from sqlalchemy import text
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from app.config import get_settings

MIGRATIONS = Path(__file__).parents[2] / "chat-api"
INTERNAL = {"Authorization": "Bearer internal"}

os.environ.update(
    ENVIRONMENT="local", AUTH_MODE="dev", DB_TLS="false", VALKEY_TLS="false", VALKEY_CLUSTER="false",
    DB_NAME="xop", DB_USERNAME="xop", DB_PASSWORD="xop", INTERNAL_API_TOKEN="internal", MCP_AUTH_TOKEN="mcp",
)  # fmt: skip


def tool(name: str, *, reads: bool = True, **schema: Any) -> Tool:
    return Tool(
        name=name,
        description=f"Does {name}",
        input_schema={"type": "object", "properties": {}, **schema},
        annotations=ToolAnnotations(read_only_hint=reads),
    )


TAXI = [
    *(tool(name) for name in ("estimate_fare", "ride_status", "scooters_nearby", "transit_route")),
    *(tool(name, reads=False) for name in ("book_ride", "cancel_ride")),
]


class FakeClient:
    """Offers `tools`, or fails while there are none."""

    def __init__(self) -> None:
        self.tools: list[Tool] | None = TAXI
        self.asked: list[tuple[str, str | None]] = []

    async def list_tools(self, url: str, auth_secret: str | None) -> list[Tool]:
        self.asked.append((url, auth_secret))
        if self.tools is None:
            raise TimeoutError
        return self.tools


@pytest.fixture(scope="session")
def servers() -> Iterator[None]:
    postgres = PostgresContainer("postgres:16-alpine", username="xop", password="xop", dbname="xop")
    valkey = DockerContainer("valkey/valkey:8-alpine").with_exposed_ports(6379)
    valkey.waiting_for(LogMessageWaitStrategy("Ready to accept connections"))
    with postgres, valkey:
        os.environ.update(
            DB_HOST=postgres.get_container_host_ip(), DB_PORT=str(postgres.get_exposed_port(5432)),
            VALKEY_HOST=valkey.get_container_host_ip(), VALKEY_PORT=str(valkey.get_exposed_port(6379)),
        )  # fmt: skip
        get_settings.cache_clear()
        command = [sys.executable, "-m", "alembic", "upgrade", "head"]
        result = subprocess.run(command, cwd=MIGRATIONS, check=False, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        yield


@pytest.fixture
async def api(servers: None, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[SimpleNamespace]:
    """The application with a fake MCP server. Health is checked only when a test asks for it."""
    from app.health import HealthChecks  # noqa: PLC0415
    from app.main import create_app  # noqa: PLC0415 - reads the settings

    async def wait(_: HealthChecks) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(HealthChecks, "run_forever", wait)

    app = create_app()
    async with app.router.lifespan_context(app):
        checks = app.state.checks
        checks.client = FakeClient()
        checks.seconds = 0  # always due
        async with app.state.sessions() as session:
            await session.execute(
                text(
                    "UPDATE mcp_servers SET health = 'unknown', consecutive_failures = 0, last_checked_at = NULL"
                )
            )
            await session.execute(text("UPDATE mcp_tools SET input_schema = NULL"))
            # One service is enough here, and the fake client offers the same to every server.
            await session.execute(text("DELETE FROM mcp_servers WHERE name <> 'yandex-go'"))
            await session.execute(
                text(
                    "DELETE FROM mcp_tools WHERE name NOT IN ('yandex-go.estimate_fare', 'yandex-go.ride_status',"
                    " 'yandex-go.scooters_nearby', 'yandex-go.transit_route', 'yandex-go.book_ride',"
                    " 'yandex-go.cancel_ride')"
                )
            )
            await session.commit()
        await app.state.cache.invalidate()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://registry/api/registry") as client:
            yield SimpleNamespace(client=client, state=app.state, checks=checks, mcp=checks.client)


def bearer(name: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {dev_token(name)}"}


async def user_id(api: SimpleNamespace, name: str) -> uuid.UUID:
    await api.client.get("/services", headers=bearer(name))  # creates the user
    async with api.state.sessions() as session:
        found = await session.scalar(
            text("SELECT id FROM users WHERE cognito_sub = :s"), {"s": f"dev-{name}"}
        )
    assert isinstance(found, uuid.UUID)
    return found


async def effective(api: SimpleNamespace, user: uuid.UUID) -> list[str]:
    response = await api.client.get(f"/internal/effective-tools/{user}", headers=INTERNAL)
    assert response.status_code == 200
    return [t["name"].removeprefix("yandex-go.") for t in response.json()]
