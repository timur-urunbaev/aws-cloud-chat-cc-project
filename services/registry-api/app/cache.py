"""Keeps the tools of each user in Valkey."""

import json
import uuid
from typing import Any

import structlog
from api_common.valkey import Valkey
from redis.exceptions import RedisError

log = structlog.get_logger()

VERSION = "tools:version"
TTL_SECONDS = 300


class ToolCache:
    """A key contains the version, so a list that was read before a change is never found after it."""

    def __init__(self, valkey: Valkey) -> None:
        self.valkey = valkey

    async def version(self) -> str | None:
        """None without Valkey: then nothing is cached."""
        try:
            return str(await self.valkey.get(VERSION) or 0)
        except (RedisError, OSError) as error:
            log.warning("tool_cache_skipped", error=repr(error))
            return None

    async def get(self, user_id: uuid.UUID, version: str | None) -> list[dict[str, Any]] | None:
        if version is None:
            return None
        try:
            saved = await self.valkey.get(f"tools:user:{user_id}:{version}")
        except (RedisError, OSError):
            return None
        return json.loads(saved) if saved else None

    async def put(self, user_id: uuid.UUID, version: str | None, tools: list[dict[str, Any]]) -> None:
        if version is None:
            return
        try:
            await self.valkey.set(f"tools:user:{user_id}:{version}", json.dumps(tools), ex=TTL_SECONDS)
        except (RedisError, OSError) as error:
            log.warning("tool_cache_skipped", error=repr(error))

    async def invalidate(self) -> None:
        """After every change of services, tools or settings, once it is committed."""
        try:
            await self.valkey.incr(VERSION)
        except (RedisError, OSError) as error:
            log.warning("tool_cache_not_invalidated", error=repr(error))
