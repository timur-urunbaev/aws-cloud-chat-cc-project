"""Valkey client and the limit on messages per user."""

import time
import uuid

import structlog
from redis.asyncio import Redis, RedisCluster
from redis.exceptions import RedisError

from app.config import Settings
from app.errors import ApiError

log = structlog.get_logger()

type Valkey = Redis | RedisCluster


def create_valkey(settings: Settings) -> Valkey:
    """Does not connect yet. ElastiCache Serverless speaks only the cluster protocol."""
    client = RedisCluster if settings.valkey_cluster else Redis
    return client(
        host=settings.valkey_host,
        port=settings.valkey_port,
        ssl=settings.valkey_tls,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


class RateLimiter:
    def __init__(self, valkey: Valkey, per_minute: int) -> None:
        self.valkey = valkey
        self.per_minute = per_minute

    async def check(self, user_id: uuid.UUID) -> None:
        """Counts one message. Raises 429 above the limit."""
        minute, second = divmod(int(time.time()), 60)
        key = f"rl:user:{user_id}:{minute}"
        try:
            async with self.valkey.pipeline() as pipe:
                pipe.incr(key)
                pipe.expire(key, 120)
                count, _ = await pipe.execute()
        except (RedisError, OSError) as error:
            # A cache outage must not stop the chat. WAF still limits each address.
            log.warning("rate_limit_skipped", error=repr(error))
            return
        if count > self.per_minute:
            raise ApiError(
                429,
                "rate_limited",
                "Too many messages. Try again in a minute.",
                {"Retry-After": str(60 - second)},
            )
