"""The FastAPI application."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from api_common.auth import create_verifier
from api_common.db import create_engine
from api_common.errors import ApiError, handle_api_error, handle_invalid_request
from api_common.logs import RequestLogMiddleware, configure_logging
from api_common.mcp import MCPClient, MCPTokens
from api_common.valkey import create_valkey
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.cache import ToolCache
from app.config import get_settings
from app.health import HealthChecks
from app.services import router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = create_engine(settings)
    valkey = create_valkey(settings)
    async with httpx.AsyncClient() as http:
        app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
        app.state.verifier = create_verifier(settings, http)
        app.state.internal_token = settings.internal_api_token.get_secret_value()
        app.state.cache = ToolCache(valkey)
        client = MCPClient(MCPTokens(settings))
        app.state.checks = HealthChecks(
            app.state.sessions, client, app.state.cache, settings.health_check_seconds
        )
        checking = asyncio.create_task(app.state.checks.run_forever())
        yield
        checking.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await checking
    await valkey.aclose()
    await engine.dispose()


async def healthz() -> dict[str, str]:
    """Does not touch the database: its outage must not make ECS restart every task."""
    return {"status": "ok"}


def create_app() -> FastAPI:
    configure_logging()
    local = get_settings().environment == "local"
    app = FastAPI(
        title="Xop registry-api",
        lifespan=lifespan,
        docs_url="/api/registry/docs" if local else None,
        redoc_url=None,
        openapi_url="/api/registry/openapi.json" if local else None,
    )
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(RequestValidationError, handle_invalid_request)
    app.add_api_route("/healthz", healthz, include_in_schema=False)
    app.include_router(router, prefix="/api/registry")
    return app
