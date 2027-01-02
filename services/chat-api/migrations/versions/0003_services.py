"""services, their MCP servers and tools"""

import uuid
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"

POLICIES = "policy IN ('read', 'write', 'payment')"


def timestamp(name: str, *, now: bool = False) -> sa.Column[Any]:
    default = sa.text("now()") if now else None
    return sa.Column(name, postgresql.TIMESTAMP(timezone=True), server_default=default, nullable=not now)


def json(name: str, default: str | None = None, *, nullable: bool = False) -> sa.Column[Any]:
    server_default = sa.text(default) if default else None
    return sa.Column(
        name, postgresql.JSONB(astext_type=sa.Text()), server_default=server_default, nullable=nullable
    )


def upgrade() -> None:
    servers = op.create_table(
        "mcp_servers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("transport", sa.String(), server_default="streamable-http", nullable=False),
        sa.Column("auth_secret", sa.String(), nullable=True),
        sa.Column("health", sa.String(), server_default="unknown", nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), server_default="0", nullable=False),
        timestamp("last_refreshed_at"),
        timestamp("last_checked_at"),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("transport IN ('streamable-http')", name="mcp_servers_transport_check"),
        sa.CheckConstraint("health IN ('unknown', 'healthy', 'unhealthy')", name="mcp_servers_health_check"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    services = op.create_table(
        "services",
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name_uz", sa.String(), nullable=False),
        sa.Column("name_ru", sa.String(), nullable=False),
        sa.Column("name_en", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("logo_url", sa.String(), nullable=True),
        sa.Column("accent_color", sa.String(), nullable=True),
        sa.Column("mcp_server_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="100", nullable=False),
        sa.ForeignKeyConstraint(["mcp_server_id"], ["mcp_servers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("slug"),
    )
    tools = op.create_table(
        "mcp_tools",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("server_id", sa.Uuid(), nullable=False),
        sa.Column("service_slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), server_default="", nullable=False),
        json("input_schema", nullable=True),
        json("annotations", "'{}'"),
        sa.Column("policy", sa.String(), nullable=False),
        sa.Column("max_amount_uzs", sa.BigInteger(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(POLICIES, name="mcp_tools_policy_check"),
        sa.ForeignKeyConstraint(["server_id"], ["mcp_servers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["service_slug"], ["services.slug"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "user_service_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("service_slug", sa.String(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        json("permissions", "'{}'"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["service_slug"], ["services.slug"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "service_slug"),
    )
    op.create_table(
        "tool_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tool_name", sa.String(), nullable=False),
        sa.Column("policy", sa.String(), nullable=False),
        json("args"),
        sa.Column("args_hash", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=False),
        json("result_summary", nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        timestamp("created_at", now=True),
        timestamp("updated_at", now=True),
        sa.CheckConstraint(POLICIES, name="tool_calls_policy_check"),
        sa.CheckConstraint(
            "status IN ('pending_confirmation', 'confirmed', 'executed', 'rejected', 'expired', 'failed', "
            "'blocked')",
            name="tool_calls_status_check",
        ),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("tool_calls_message_idx", "tool_calls", ["message_id"])

    # The other services come together with their servers. mcp-commerce is registered by hand.
    taxi = uuid.UUID("0194c000-0000-7000-8000-000000000001")
    op.bulk_insert(
        servers,
        [
            {
                "id": taxi, "name": "yandex-go", "url": "http://mcp-taxi:8080/yandex-go/mcp",
                "auth_secret": "mcp-taxi",
            }
        ],
    )  # fmt: skip
    op.bulk_insert(
        services,
        [
            {
                "slug": "yandex-go", "name_uz": "Yandex Go", "name_ru": "Yandex Go", "name_en": "Yandex Go",
                "category": "transport", "mcp_server_id": taxi, "enabled": True, "sort_order": 10,
            }
        ],
    )  # fmt: skip
    # The policies are ours. registry-api fills in the rest from the server.
    policies = {
        "estimate_fare": "read",
        "ride_status": "read",
        "scooters_nearby": "read",
        "transit_route": "read",
        "book_ride": "write",
        "cancel_ride": "write",
    }
    op.bulk_insert(
        tools,
        [
            {
                "id": uuid.uuid4(), "server_id": taxi, "service_slug": "yandex-go",
                "name": f"yandex-go.{name}", "policy": policy, "enabled": True,
            }
            for name, policy in policies.items()
        ],
    )  # fmt: skip


def downgrade() -> None:
    for table in ("tool_calls", "user_service_settings", "mcp_tools", "services", "mcp_servers"):
        op.drop_table(table)
