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
from fastapi import APIRouter, FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import admin, conversations, me, messages
from app.config import get_settings
from app.limits.ratelimit import RateLimiter
from app.limits.streams import StreamLocks
from app.llm.create import create_provider
from app.orchestrator.reply import ActiveReplies
from app.orchestrator.title import Titles
from app.tools.catalog import ToolCatalog


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Creates the clients. None of them connects before the first request."""
    settings = get_settings()
    engine = create_engine(settings)
    valkey = create_valkey(settings)
    async with httpx.AsyncClient() as http:
        app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
        app.state.verifier = create_verifier(settings, http)
        app.state.rate_limiter = RateLimiter(valkey, settings.messages_per_minute)
        app.state.stream_locks = StreamLocks(valkey)
        app.state.provider = create_provider(settings)
        app.state.catalog = ToolCatalog(
            http, settings.registry_url, settings.internal_api_token.get_secret_value()
        )
        app.state.mcp = MCPClient(MCPTokens(settings), settings.tool_timeout_seconds)
        app.state.token_budget = settings.conversation_token_budget
        app.state.titles = Titles(app.state.sessions)
        app.state.heartbeat_seconds = settings.heartbeat_seconds
        app.state.replies = ActiveReplies()
        reporting = asyncio.create_task(app.state.replies.report_forever())
        yield
        await app.state.replies.stop_all()
        await app.state.titles.stop_all()
        reporting.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await reporting
    await valkey.aclose()
    await engine.dispose()


async def healthz() -> dict[str, str]:
    """Does not touch the database: its outage must not make ECS restart every task."""
    return {"status": "ok"}


def create_app() -> FastAPI:
    configure_logging()
    local = get_settings().environment == "local"
    app = FastAPI(
        title="Xop chat-api",
        lifespan=lifespan,
        docs_url="/api/docs" if local else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if local else None,
    )
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(RequestValidationError, handle_invalid_request)

    app.add_api_route("/healthz", healthz, include_in_schema=False)  # ALB and ECS
    api = APIRouter(prefix="/api")
    api.add_api_route("/healthz", healthz)  # through CloudFront
    for module in (me, conversations, messages, admin):
        api.include_router(module.router)
    app.include_router(api)
    return app
