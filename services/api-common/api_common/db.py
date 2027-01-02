"""Database engine and the session dependency."""

import ssl
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from api_common.config import ApiSettings


def create_engine(settings: ApiSettings) -> AsyncEngine:
    """Does not connect yet, so the service starts and stays healthy without a database."""
    connect_args: dict[str, Any] = {"timeout": 5}
    if settings.db_tls:
        connect_args["ssl"] = ssl.create_default_context(cafile=settings.db_ca_file)
    return create_async_engine(
        settings.db_url,
        connect_args=connect_args,
        # At most 7 connections per task: 10 tasks must fit into db.t4g.micro.
        pool_size=5,
        max_overflow=2,
        pool_pre_ping=True,
    )


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessions() as session:
        yield session


Session = Annotated[AsyncSession, Depends(get_session)]
