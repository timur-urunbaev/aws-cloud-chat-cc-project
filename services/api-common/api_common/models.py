"""Tables of specs/001-chat-core/data-model.md and specs/002-mcp-services/data-model.md."""

import os
import time
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

type Language = Literal["uz", "ru", "en"]
type Health = Literal["unknown", "healthy", "unhealthy"]
type Policy = Literal["read", "write", "payment"]


def uuid7() -> uuid.UUID:
    """Ids that sort by creation time. In the standard library from Python 3.14."""
    value = (time.time_ns() // 1_000_000) << 80 | int.from_bytes(os.urandom(10))
    value = value & ~(0xF << 76) | 7 << 76  # version
    value = value & ~(0x3 << 62) | 2 << 62  # variant
    return uuid.UUID(int=value)


class Base(DeclarativeBase):
    type_annotation_map = {  # noqa: RUF012 - read by SQLAlchemy
        datetime: TIMESTAMP(timezone=True),
        list[dict[str, Any]]: JSONB,
        dict[str, Any]: JSONB,
    }


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("language IN ('uz', 'ru', 'en')", name="users_language_check"),
        CheckConstraint("role IN ('user', 'admin')", name="users_role_check"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    cognito_sub: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str | None]
    language: Mapped[Language] = mapped_column(String, server_default="uz")
    role: Mapped[str] = mapped_column(server_default="user")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'deleted')", name="conversations_status_check"),
        Index("conversations_user_updated_idx", "user_id", text("updated_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str | None]
    summary: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="active")
    tokens_total: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'tool')", name="messages_role_check"),
        CheckConstraint("status IN ('complete', 'interrupted', 'failed')", name="messages_status_check"),
        Index("messages_conversation_created_idx", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str]
    content: Mapped[list[dict[str, Any]]]
    language: Mapped[str | None]
    provider: Mapped[str | None]
    model: Mapped[str | None]
    tokens_in: Mapped[int] = mapped_column(server_default="0")
    tokens_out: Mapped[int] = mapped_column(server_default="0")
    tokens_cached: Mapped[int] = mapped_column(server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default="0")
    status: Mapped[str]
    request_id: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class LLMCall(Base):
    """A call that is not a reply, but costs money."""

    __tablename__ = "llm_calls"
    __table_args__ = (CheckConstraint("purpose IN ('title')", name="llm_calls_purpose_check"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    purpose: Mapped[str]
    provider: Mapped[str]
    model: Mapped[str]
    tokens_in: Mapped[int] = mapped_column(server_default="0")
    tokens_out: Mapped[int] = mapped_column(server_default="0")
    tokens_cached: Mapped[int] = mapped_column(server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ProviderPrice(Base):
    __tablename__ = "provider_prices"

    provider: Mapped[str] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(primary_key=True)
    valid_from: Mapped[date] = mapped_column(primary_key=True)
    usd_per_mtok_in: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    usd_per_mtok_out: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    usd_per_mtok_cached: Mapped[Decimal] = mapped_column(Numeric(10, 4))


class MCPServer(Base):
    __tablename__ = "mcp_servers"
    __table_args__ = (
        CheckConstraint("transport IN ('streamable-http')", name="mcp_servers_transport_check"),
        CheckConstraint("health IN ('unknown', 'healthy', 'unhealthy')", name="mcp_servers_health_check"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    name: Mapped[str] = mapped_column(unique=True)
    url: Mapped[str]
    transport: Mapped[str] = mapped_column(server_default="streamable-http")
    auth_secret: Mapped[str | None]
    health: Mapped[Health] = mapped_column(String, server_default="unknown")
    consecutive_failures: Mapped[int] = mapped_column(server_default="0")
    last_refreshed_at: Mapped[datetime | None]
    last_checked_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Service(Base):
    __tablename__ = "services"

    slug: Mapped[str] = mapped_column(primary_key=True)
    name_uz: Mapped[str]
    name_ru: Mapped[str]
    name_en: Mapped[str]
    category: Mapped[str]
    logo_url: Mapped[str | None]
    accent_color: Mapped[str | None]
    mcp_server_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mcp_servers.id", ondelete="CASCADE"))
    enabled: Mapped[bool] = mapped_column(server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(server_default="100")


class MCPTool(Base):
    __tablename__ = "mcp_tools"
    __table_args__ = (
        CheckConstraint("policy IN ('read', 'write', 'payment')", name="mcp_tools_policy_check"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    server_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mcp_servers.id", ondelete="CASCADE"))
    service_slug: Mapped[str] = mapped_column(ForeignKey("services.slug", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(server_default="")
    # NULL while the server does not offer the tool.
    input_schema: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    annotations: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'"))
    policy: Mapped[Policy] = mapped_column(String)
    max_amount_uzs: Mapped[int | None] = mapped_column(BigInteger)
    enabled: Mapped[bool] = mapped_column(server_default=text("false"))


class UserServiceSetting(Base):
    __tablename__ = "user_service_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    service_slug: Mapped[str] = mapped_column(
        ForeignKey("services.slug", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    permissions: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'"))


class ToolCall(Base):
    __tablename__ = "tool_calls"
    __table_args__ = (
        CheckConstraint("policy IN ('read', 'write', 'payment')", name="tool_calls_policy_check"),
        CheckConstraint(
            "status IN ('pending_confirmation', 'confirmed', 'executed', 'rejected', 'expired', 'failed', "
            "'blocked')",
            name="tool_calls_status_check",
        ),
        Index("tool_calls_message_idx", "message_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    tool_name: Mapped[str]
    policy: Mapped[Policy] = mapped_column(String)
    args: Mapped[dict[str, Any]]
    args_hash: Mapped[str]
    status: Mapped[str]
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    result_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    latency_ms: Mapped[int | None]
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
