"""Real Postgres and Valkey in containers, shared by the whole run."""

import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from app.auth.dev_token import dev_token
from app.config import get_settings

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
async def app(servers: None) -> AsyncIterator[object]:
    from app.main import create_app  # noqa: PLC0415 - reads the settings

    application = create_app()
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app: object) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:  # type: ignore[arg-type]
        yield client


def bearer(name: str, *, admin: bool = False) -> dict[str, str]:
    return {"Authorization": f"Bearer {dev_token(name, admin=admin)}"}
