"""food, payments and the mobile operator"""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"

servers = sa.table(
    "mcp_servers", sa.column("id", sa.Uuid), *(sa.column(name) for name in ("name", "url", "auth_secret"))
)
services = sa.table(
    "services",
    sa.column("mcp_server_id", sa.Uuid),
    *(sa.column(c) for c in ("slug", "name_uz", "name_ru", "name_en", "category", "enabled", "sort_order")),
)
tools = sa.table(
    "mcp_tools",
    sa.column("id", sa.Uuid),
    sa.column("server_id", sa.Uuid),
    *(sa.column(name) for name in ("service_slug", "name", "policy", "max_amount_uzs", "enabled")),
)

FOOD = {"search_restaurants": "read", "get_menu": "read", "order_status": "read", "create_order": "write"}
# Slug, name, category, process and tools: specs/002-mcp-services/contracts/mcp-tools.md.
SERVICES = [
    ("yandex-eda", "Yandex Eda", "food", "mcp-food", FOOD),
    ("uzum-tezkor", "Uzum Tezkor", "food", "mcp-food", FOOD),
    (
        "uzum-bank", "Uzum Bank", "payments", "mcp-billing",
        {
            "list_providers": "read", "get_debt": "read", "get_balance": "read", "pay_bill": "payment",
            "transfer_p2p": "payment", "apply_installment": "payment", "change_card_limit": "payment",
        },
    ),
    (
        "ucell", "Ucell", "telecom", "mcp-billing",
        {"get_balance": "read", "list_tariffs": "read", "top_up": "payment", "activate_package": "write"},
    ),
]  # fmt: skip
LIMITS_UZS = {
    "uzum-bank.pay_bill": 1_000_000,
    "uzum-bank.transfer_p2p": 500_000,
    "ucell.top_up": 200_000,
}
# They show in 003 what an admin has not allowed.
OFF = {"uzum-bank.apply_installment", "uzum-bank.change_card_limit"}


def upgrade() -> None:
    for number, (slug, title, category, process, policies) in enumerate(SERVICES, start=2):
        server_id = uuid.UUID(f"0194c000-0000-7000-8000-{number:012}")
        url = f"http://{process}:8080/{slug}/mcp"
        op.bulk_insert(servers, [{"id": server_id, "name": slug, "url": url, "auth_secret": process}])
        op.bulk_insert(
            services,
            [
                {
                    "slug": slug, "name_uz": title, "name_ru": title, "name_en": title, "category": category,
                    "mcp_server_id": server_id, "enabled": True, "sort_order": number * 10,
                }
            ],
        )  # fmt: skip
        op.bulk_insert(
            tools,
            [
                {
                    "id": uuid.uuid4(), "server_id": server_id, "service_slug": slug,
                    "name": f"{slug}.{name}", "policy": policy,
                    "max_amount_uzs": LIMITS_UZS.get(f"{slug}.{name}"),
                    "enabled": f"{slug}.{name}" not in OFF,
                }
                for name, policy in policies.items()
            ],
        )  # fmt: skip


def downgrade() -> None:
    # Services and tools go with their servers.
    slugs = [slug for slug, *_ in SERVICES]
    op.execute(servers.delete().where(servers.c.name.in_(slugs)))
