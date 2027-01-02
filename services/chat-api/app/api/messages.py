"""Sends a message and streams the reply: specs/001-chat-core/contracts/sse-events.md."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any

from api_common.auth import CurrentUser
from api_common.db import Session
from api_common.errors import ApiError
from api_common.models import Message, User, uuid7
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.contextvars import bind_contextvars

from app.api.conversations import own_conversation
from app.api.text import WithoutNul
from app.i18n.detect import detect_language
from app.orchestrator.prompt import build_request, load_history
from app.orchestrator.reply import Reply, ReplyContext

router = APIRouter(prefix="/conversations/{conversation_id}")

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,50}$")]


class SendMessage(BaseModel):
    # Chosen by the client, so that it can send the same message again after a lost connection.
    id: uuid.UUID | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000), WithoutNul]
    # Accepted now, used with the search in the input field (004 T018).
    mentioned_services: Annotated[list[Slug], Field(max_length=8)] = []


async def is_repeated(
    session: AsyncSession, user: User, conversation_id: uuid.UUID, body: SendMessage
) -> bool:
    """Whether the message is saved already and only needs another reply."""
    if body.id is None or (saved := await session.get(Message, body.id)) is None:
        return False
    last = await session.scalar(
        select(Message.id)
        .where(Message.conversation_id == conversation_id, Message.role == "user")
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )
    if last != saved.id or saved.content != [{"type": "text", "text": body.text}]:
        raise ApiError(422, "invalid_request", user.language)
    return True


def format_event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def sse(reply: Reply, heartbeat_seconds: float) -> AsyncIterator[str]:
    try:
        while True:
            try:
                event = await asyncio.wait_for(reply.events.get(), heartbeat_seconds)
            except TimeoutError:
                yield ": ping\n\n"
                continue
            if event is None:
                return
            yield format_event(*event)
    finally:
        reply.stop()  # nothing to stop unless the client is gone


@router.post("/messages", response_class=StreamingResponse)
async def send_message(
    conversation_id: uuid.UUID, body: SendMessage, user: CurrentUser, session: Session, request: Request
) -> StreamingResponse:
    state = request.app.state
    bind_contextvars(conversation_id=str(conversation_id))
    conversation = await own_conversation(session, user, conversation_id)
    await state.rate_limiter.check(user.id, user.language)
    # The last reply may go over it: its size is not known in advance.
    if conversation.tokens_total >= state.token_budget:
        raise ApiError(429, "budget_exceeded", user.language)

    language = detect_language(body.text, user.language)
    message_id = uuid7()
    tools = await state.catalog.load(user.id)
    await state.stream_locks.acquire(conversation_id, message_id, user.language)
    try:
        if not await is_repeated(session, user, conversation_id, body):
            session.add(
                Message(
                    id=body.id or uuid7(),
                    conversation_id=conversation_id,
                    role="user",
                    content=[{"type": "text", "text": body.text}],
                    language=language,
                    status="complete",
                    request_id=request.state.request_id,
                    # By the same clock as the reply, which comes after it.
                    created_at=datetime.now(UTC),
                )
            )
            await session.flush()
        llm_request = build_request(
            language, await load_history(session, conversation_id), [tool.definition() for tool in tools]
        )
        # Also gives the connection back: a stream must not hold one for minutes.
        await session.commit()
    except BaseException:
        await state.stream_locks.release(conversation_id, message_id)
        raise

    context = ReplyContext(
        message_id=message_id,
        conversation_id=conversation_id,
        request_id=request.state.request_id,
        user_id=user.id,
        request=llm_request,
        tools=tools,
        show_usage=user.role == "admin",
        question=body.text,
        needs_title=conversation.summary is None,
    )
    reply = Reply(
        context,
        state.provider,
        state.sessions,
        state.stream_locks,
        state.titles,
        mcp=state.mcp,
        is_disconnected=request.is_disconnected,
    )
    state.replies.add(reply)
    return StreamingResponse(
        sse(reply, state.heartbeat_seconds),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/cancel", status_code=202)
async def cancel(conversation_id: uuid.UUID, user: CurrentUser, session: Session, request: Request) -> None:
    await own_conversation(session, user, conversation_id)
    await request.app.state.stream_locks.cancel(conversation_id)
