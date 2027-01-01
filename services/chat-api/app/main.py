"""The FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import me
from app.auth.jwt import create_verifier
from app.config import get_settings
from app.db.session import create_engine
from app.errors import ApiError, handle_api_error
from app.limits.ratelimit import RateLimiter, create_valkey
from app.telemetry.logging import RequestLogMiddleware, configure_logging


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
        yield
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

    app.add_api_route("/healthz", healthz, include_in_schema=False)  # ALB and ECS
    api = APIRouter(prefix="/api")
    api.add_api_route("/healthz", healthz)  # through CloudFront
    api.include_router(me.router)
    app.include_router(api)
    return app
