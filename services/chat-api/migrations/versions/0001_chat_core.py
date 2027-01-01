"""chat core"""

from datetime import date

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None


def upgrade() -> None:
    prices = op.create_table(
        "provider_prices",
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("usd_per_mtok_in", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("usd_per_mtok_out", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("usd_per_mtok_cached", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.PrimaryKeyConstraint("provider", "model", "valid_from"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cognito_sub", sa.String(), nullable=False),
        sa.Column("display_name", sa.String(), nullable=True),
        sa.Column("language", sa.String(), server_default="uz", nullable=False),
        sa.Column("role", sa.String(), server_default="user", nullable=False),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("language IN ('uz', 'ru', 'en')", name="users_language_check"),
        sa.CheckConstraint("role IN ('user', 'admin')", name="users_role_check"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cognito_sub"),
    )
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("summary", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("tokens_total", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("status IN ('active', 'deleted')", name="conversations_status_check"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "conversations_user_updated_idx",
        "conversations",
        ["user_id", sa.literal_column("updated_at DESC")],
        unique=False,
    )
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("language", sa.String(), nullable=True),
        sa.Column("provider", sa.String(), nullable=True),
        sa.Column("model", sa.String(), nullable=True),
        sa.Column("tokens_in", sa.Integer(), server_default="0", nullable=False),
        sa.Column("tokens_out", sa.Integer(), server_default="0", nullable=False),
        sa.Column("tokens_cached", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=12, scale=6), server_default="0", nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("request_id", sa.String(), nullable=True),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("role IN ('user', 'assistant', 'tool')", name="messages_role_check"),
        sa.CheckConstraint("status IN ('complete', 'interrupted', 'failed')", name="messages_status_check"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "messages_conversation_created_idx", "messages", ["conversation_id", "created_at"], unique=False
    )

    # List prices of 2027-01-01. Check them again before experiment E3. Haiku costs five
    # times as much for prompts above 100k tokens, and writing to the cache costs 1.25
    # of the input price: neither fits this table.
    today = date(2027, 1, 1)
    columns = [c.name for c in prices.columns]
    rows = [
        ("anthropic", "claude-haiku-5-5", today, "0.10", "0.50", "0.01"),
        ("openai", "gpt-6-luna", today, "0.10", "0.50", "0.01"),
        ("mock", "mock-1", today, "0", "0", "0"),
    ]
    op.bulk_insert(prices, [dict(zip(columns, row, strict=True)) for row in rows])


def downgrade() -> None:
    op.drop_index("messages_conversation_created_idx", table_name="messages")
    op.drop_table("messages")
    op.drop_index("conversations_user_updated_idx", table_name="conversations")
    op.drop_table("conversations")
    op.drop_table("users")
    op.drop_table("provider_prices")
