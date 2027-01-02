"""Writes one reply in the background and saves it, whether or not the client stays."""

import asyncio
import contextlib
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

import structlog
from api_common.error_texts import error_text
from api_common.mcp import MCPClient
from api_common.metrics import emit
from api_common.models import Conversation, Message
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.billing.pricing import price_usage
from app.billing.report import report_usage
from app.limits.streams import StreamLocks
from app.llm.base import ChatRequest, LLMError, LLMProvider
from app.orchestrator.loop import Event, Turn, run
from app.orchestrator.title import Titles, build_title_request
from app.tools.catalog import Tool
from app.tools.executor import ToolRunner

log = structlog.get_logger()

# Limit for noticing a closed tab or a cancel: 5 s (spec, edge cases).
WATCH_SECONDS = 2


@dataclass(frozen=True)
class ReplyContext:
    message_id: uuid.UUID
    conversation_id: uuid.UUID
    request_id: str
    user_id: uuid.UUID
    request: ChatRequest
    tools: Sequence[Tool]
    show_usage: bool
    question: str
    needs_title: bool


class Reply:
    """`events` gets the SSE events, then None."""

    def __init__(
        self,
        context: ReplyContext,
        provider: LLMProvider,
        sessions: async_sessionmaker[AsyncSession],
        locks: StreamLocks,
        titles: Titles,
        *,
        mcp: MCPClient,
        is_disconnected: Callable[[], Awaitable[bool]],
    ) -> None:
        self.context = context
        self.provider = provider
        self.sessions = sessions
        self.locks = locks
        self.titles = titles
        self.is_disconnected = is_disconnected
        self.turn = Turn()
        self.events: asyncio.Queue[Event | None] = asyncio.Queue()
        self.tools = ToolRunner(
            context.tools, mcp, self.events.put_nowait, user_id=context.user_id, message_id=context.message_id
        )
        self.started_at = datetime.now(UTC)
        start = {
            "message_id": str(context.message_id),
            "provider": provider.name,
            "model": provider.model,
        }
        self.events.put_nowait(("message_start", start))
        self.writing = asyncio.create_task(self.write())
        self.task = asyncio.create_task(self.finish())

    def stop(self) -> None:
        """Stops the model. What is written so far is still saved."""
        self.writing.cancel()

    async def write(self) -> None:
        async for event in run(self.provider, self.context.request, self.turn, self.tools.run):
            self.events.put_nowait(event)

    async def watch(self) -> None:
        while True:
            await asyncio.sleep(WATCH_SECONDS)
            if await self.is_disconnected() or not await self.locks.renew(self.context.conversation_id):
                self.stop()
                return

    async def finish(self) -> None:
        """A task of its own, so that `stop` cannot interrupt the saving."""
        context = self.context
        started = time.perf_counter()
        watching = asyncio.create_task(self.watch())
        status: Literal["complete", "interrupted", "failed"] = "complete"
        error = None
        try:
            await self.writing
        except asyncio.CancelledError:
            status = "interrupted"
        except LLMError as failure:
            log.warning("llm_failed", provider=self.provider.name, reason=failure.reason)
            status, error = "failed", failure.code
        except Exception:
            log.exception("reply_failed")
            status, error = "failed", "internal"
        seconds = time.perf_counter() - started

        try:
            cost = await self.save(status)
            if context.show_usage:
                self.events.put_nowait(("usage", {**self.turn.usage.reported(), "cost_usd": float(cost)}))
            await self.report(status, cost, seconds)
        except Exception:
            log.exception("reply_not_saved")
            error = error or "internal"
        finally:
            watching.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watching
            await self.locks.release(context.conversation_id, context.message_id)
            self.end(status, error)
        if context.needs_title and status == "complete" and not error:
            answer = "".join(block["text"] for block in self.turn.content if block["type"] == "text")
            request = build_title_request(context.request.language, context.question, answer)
            self.titles.start(self.provider, context.conversation_id, request)

    def end(self, status: str, error: str | None) -> None:
        if error:
            message = error_text(error, self.context.request.language)
            self.events.put_nowait(
                ("error", {"code": error, "message_localized": message, "retryable": error != "refused"})
            )
        else:
            self.events.put_nowait(("done", {"message_id": str(self.context.message_id), "status": status}))
        self.events.put_nowait(None)

    async def save(self, status: str) -> Decimal:
        context, usage = self.context, self.turn.usage
        async with self.sessions() as session:
            cost = await price_usage(session, self.provider.name, self.provider.model, self.turn.usages)
            session.add(
                Message(
                    id=context.message_id,
                    conversation_id=context.conversation_id,
                    role="assistant",
                    content=self.turn.content,
                    language=context.request.language,
                    provider=self.provider.name,
                    model=self.provider.model,
                    cost_usd=cost,
                    status=status,
                    request_id=context.request_id,
                    created_at=self.started_at,
                    **usage.reported(),
                )
            )
            await session.flush()  # the calls refer to the message
            session.add_all(self.tools.calls)
            tokens = usage.tokens_in + usage.tokens_out + usage.tokens_cached
            await session.execute(
                update(Conversation)
                .where(Conversation.id == context.conversation_id)
                .values(tokens_total=Conversation.tokens_total + tokens, updated_at=func.now())
            )
            await session.commit()
        return cost

    async def report(self, status: str, cost: Decimal, seconds: float) -> None:
        usage = self.turn.usage
        await report_usage(self.provider, usage, cost)
        provider = {"provider": self.provider.name}
        metrics: dict[str, tuple[float, str]] = {"LLMLatency": (seconds * 1000, "Milliseconds")}
        if self.turn.first_token_seconds is not None:
            metrics["TTFT"] = (self.turn.first_token_seconds * 1000, "Milliseconds")
        await emit(metrics, provider)
        log.info("reply", status=status, seconds=round(seconds, 3), tokens_out=usage.tokens_out, **provider)


class ActiveReplies:
    """The replies this task is writing."""

    def __init__(self) -> None:
        self.replies: set[Reply] = set()

    def add(self, reply: Reply) -> None:
        self.replies.add(reply)
        reply.task.add_done_callback(lambda _: self.replies.discard(reply))

    async def report_forever(self) -> None:
        """Every task reports its own number, the dashboard adds them up."""
        while True:
            await emit({"ActiveStreams": (len(self.replies), "Count")})
            await asyncio.sleep(60)

    async def stop_all(self) -> None:
        """Before the process ends: saves what is written."""
        replies = list(self.replies)
        for reply in replies:
            reply.stop()
        await asyncio.gather(*(reply.task for reply in replies), return_exceptions=True)
