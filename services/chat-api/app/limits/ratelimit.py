"""The limit on messages per user."""

import time
import uuid

import structlog
from api_common.errors import ApiError
from api_common.valkey import Valkey
from redis.exceptions import RedisError

log = structlog.get_logger()


class RateLimiter:
    def __init__(self, valkey: Valkey, per_minute: int) -> None:
        self.valkey = valkey
        self.per_minute = per_minute

    async def check(self, user_id: uuid.UUID, language: str) -> None:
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
            raise ApiError(429, "rate_limited", language, {"Retry-After": str(60 - second)})
