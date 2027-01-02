"""Asks every server for its tools once a minute."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import structlog
from api_common.mcp import MCPClient
from api_common.models import MCPServer
from mcp_types import Tool
from sqlalchemy import or_, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache import ToolCache
from app.discovery import sync_tools

log = structlog.get_logger()

MAX_FAILURES = 3
# Soon again while there is no database yet or a server has just started.
RETRY_SECONDS = 5


class HealthChecks:
    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], client: MCPClient, cache: ToolCache, seconds: float
    ) -> None:
        self.sessions = sessions
        self.client = client
        self.cache = cache
        self.seconds = seconds

    async def run_forever(self) -> None:
        while True:
            try:
                well = await self.check_all()
            except Exception as error:
                log.warning("health_checks_failed", error=repr(error)[:300])
                well = False
            await asyncio.sleep(self.seconds if well else min(self.seconds, RETRY_SECONDS))

    async def check_all(self) -> bool:
        """Checks the servers that are due. Returns whether all of them answered."""
        now = datetime.now(UTC)
        # Claims them: with several tasks each server is still asked once.
        due = or_(
            MCPServer.last_checked_at.is_(None),
            MCPServer.last_checked_at < now - timedelta(seconds=self.seconds * 0.9),
            # One that failed is asked again sooner.
            (MCPServer.consecutive_failures > 0)
            & (MCPServer.last_checked_at < now - timedelta(seconds=min(self.seconds, RETRY_SECONDS) * 0.9)),
        )
        async with self.sessions() as session:
            claimed = await session.execute(
                update(MCPServer)
                .where(due)
                .values(last_checked_at=now)
                .returning(MCPServer.id, MCPServer.url, MCPServer.auth_secret)
                .execution_options(synchronize_session=False)
            )
            servers = claimed.all()
            await session.commit()
        results = await asyncio.gather(*(self.check(*server) for server in servers))
        return all(results)

    async def check(self, server_id: uuid.UUID, url: str, auth_secret: str | None) -> bool:
        tools: list[Tool] | None = None
        reason = ""
        try:
            tools = await self.client.list_tools(url, auth_secret)
        except Exception as error:
            reason = repr(error)[:300]

        async with self.sessions() as session:
            server = await session.get(MCPServer, server_id, with_for_update=True)
            if server is None:
                return True
            before = server.health
            changed = False
            if tools is None:
                server.consecutive_failures += 1
                if server.consecutive_failures >= MAX_FAILURES:
                    server.health = "unhealthy"
                log.warning(
                    "mcp_server_failed", server=server.name, count=server.consecutive_failures, error=reason
                )
            else:
                server.consecutive_failures = 0
                server.health = "healthy"
                server.last_refreshed_at = datetime.now(UTC)
                changed = await sync_tools(session, server, tools)
            changed = changed or server.health != before
            await session.commit()
        if changed:
            await self.cache.invalidate()
            log.info("mcp_server_changed", server=server.name, health=server.health)
        return tools is not None
