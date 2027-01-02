"""One reply at a time in a conversation, and a way to cancel it from any task."""

import uuid

import structlog
from api_common.errors import ApiError
from api_common.valkey import Valkey
from redis.exceptions import RedisError

log = structlog.get_logger()

# Renewed while the reply runs. If the task dies, the conversation is free again after this.
LOCK_SECONDS = 30
CANCELLED = "cancelled"


class StreamLocks:
    """If Valkey is down, replies still work, only without the protection."""

    def __init__(self, valkey: Valkey) -> None:
        self.valkey = valkey

    @staticmethod
    def key(conversation_id: uuid.UUID) -> str:
        return f"stream:active:{conversation_id}"

    async def acquire(self, conversation_id: uuid.UUID, message_id: uuid.UUID, language: str) -> None:
        try:
            free = await self.valkey.set(self.key(conversation_id), str(message_id), nx=True, ex=LOCK_SECONDS)
        except (RedisError, OSError) as error:
            log.warning("stream_lock_skipped", error=repr(error))
            return
        if not free:
            raise ApiError(409, "already_streaming", language)

    async def cancel(self, conversation_id: uuid.UUID) -> None:
        """The task that writes the reply sees this within a few seconds."""
        await self.valkey.set(self.key(conversation_id), CANCELLED, xx=True, keepttl=True)

    async def renew(self, conversation_id: uuid.UUID) -> bool:
        """False if the reply has been cancelled."""
        key = self.key(conversation_id)
        try:
            if await self.valkey.get(key) == CANCELLED:
                return False
            await self.valkey.expire(key, LOCK_SECONDS)
        except (RedisError, OSError) as error:
            log.warning("stream_lock_skipped", error=repr(error))
        return True

    async def release(self, conversation_id: uuid.UUID, message_id: uuid.UUID) -> None:
        key = self.key(conversation_id)
        try:
            # After an outage another reply may own the lock.
            if await self.valkey.get(key) in (str(message_id), CANCELLED):
                await self.valkey.delete(key)
        except (RedisError, OSError) as error:
            log.warning("stream_lock_skipped", error=repr(error))
