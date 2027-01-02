"""The user's conversations."""

import base64
import binascii
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from api_common.auth import CurrentUser
from api_common.db import Session
from api_common.errors import ApiError
from api_common.models import Conversation, Message, User
from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.api.text import WithoutNul

router = APIRouter(prefix="/conversations")


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    summary: str | None
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Literal["user", "assistant", "tool"]
    content: list[dict[str, Any]]
    provider: str | None
    status: Literal["complete", "interrupted", "failed"]
    created_at: datetime


class ConversationWithMessages(ConversationOut):
    messages: list[MessageOut]


class ConversationPage(BaseModel):
    items: list[ConversationOut]
    next_cursor: str | None


class Rename(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), WithoutNul]


async def own_conversation(session: AsyncSession, user: User, conversation_id: uuid.UUID) -> Conversation:
    """404 for conversations of other users too, so that ids cannot be probed."""
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user.id,
            Conversation.status == "active",
        )
    )
    if conversation is None:
        raise ApiError(404, "not_found", user.language)
    return conversation


def encode_cursor(conversation: Conversation) -> str:
    return base64.urlsafe_b64encode(
        f"{conversation.updated_at.isoformat()}|{conversation.id}".encode()
    ).decode()


def decode_cursor(cursor: str, language: str) -> tuple[datetime, uuid.UUID]:
    try:
        updated_at, _, last_id = base64.urlsafe_b64decode(cursor).decode().partition("|")
        return datetime.fromisoformat(updated_at), uuid.UUID(last_id)
    except (binascii.Error, ValueError) as error:
        raise ApiError(422, "invalid_request", language) from error


@router.get("")
async def list_conversations(
    user: CurrentUser,
    session: Session,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ConversationPage:
    position = tuple_(Conversation.updated_at, Conversation.id)
    query = select(Conversation).where(Conversation.user_id == user.id, Conversation.status == "active")
    if cursor:
        query = query.where(position < decode_cursor(cursor, user.language))
    found = (
        await session.scalars(
            query.order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(limit + 1)
        )
    ).all()
    return ConversationPage(
        items=[ConversationOut.model_validate(c) for c in found[:limit]],
        next_cursor=encode_cursor(found[limit - 1]) if len(found) > limit else None,
    )


@router.post("", status_code=201)
async def create_conversation(user: CurrentUser, session: Session) -> ConversationOut:
    conversation = Conversation(user_id=user.id)
    session.add(conversation)
    await session.commit()
    return ConversationOut.model_validate(conversation)


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, session: Session
) -> ConversationWithMessages:
    conversation = await own_conversation(session, user, conversation_id)
    messages = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at, Message.id)
    )
    return ConversationWithMessages(
        **ConversationOut.model_validate(conversation).model_dump(),
        messages=[MessageOut.model_validate(m) for m in messages],
    )


@router.patch("/{conversation_id}")
async def rename_conversation(
    conversation_id: uuid.UUID, changes: Rename, user: CurrentUser, session: Session
) -> ConversationOut:
    conversation = await own_conversation(session, user, conversation_id)
    conversation.title = changes.title
    flag_modified(conversation, "updated_at")  # keeps its value: a new title is not activity
    await session.commit()
    return ConversationOut.model_validate(conversation)


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, session: Session) -> None:
    conversation = await own_conversation(session, user, conversation_id)
    conversation.status = "deleted"
    await session.commit()
