"""Real Postgres and Valkey in containers, shared by the whole run."""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import uvicorn
from api_common.dev_token import dev_token
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from app.config import get_settings
from app.llm.mock import MockProvider

os.environ.update(
    ENVIRONMENT="local", AUTH_MODE="dev", DB_TLS="false", VALKEY_TLS="false", VALKEY_CLUSTER="false",
    AWS_EMF_ENVIRONMENT="local", AWS_EMF_NAMESPACE="Xop",
    # Unit tests need settings, but no servers.
    DB_HOST="unused", DB_NAME="xop", DB_USERNAME="xop", DB_PASSWORD="xop", VALKEY_HOST="unused",
)  # fmt: skip


def alembic(*args: str) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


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
        alembic("upgrade", "head")
        yield


@pytest.fixture(scope="session")
async def server(servers: None) -> AsyncIterator[uvicorn.Server]:
    """A real server: httpx alone neither streams nor disconnects."""
    from app.main import create_app  # noqa: PLC0415 - reads the settings

    config = uvicorn.Config(create_app(), host="127.0.0.1", port=0, log_config=None, access_log=False)
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    yield server
    server.should_exit = True
    await serving


@pytest.fixture
def state(server: uvicorn.Server) -> Iterator[Any]:
    """`app.state` with a fast model. Changes are undone after the test."""
    state = server.config.app.state  # type: ignore[union-attr]
    before = {name: state[name] for name in state}
    state.provider = MockProvider(0, 0, tokens=6)
    # Its requests would mix with those of the replies. Tests of titles put it back.
    state.titles = SimpleNamespace(start=lambda *_: None)
    yield state
    for name, value in before.items():
        state[name] = value


@pytest.fixture
async def client(server: uvicorn.Server, state: Any) -> AsyncIterator[httpx.AsyncClient]:
    port = server.servers[0].sockets[0].getsockname()[1]
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=20) as client:
        yield client


def bearer(name: str, *, admin: bool = False) -> dict[str, str]:
    return {"Authorization": f"Bearer {dev_token(name, admin=admin)}"}
