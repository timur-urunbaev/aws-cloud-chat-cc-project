# mcp-food

Mocks of Yandex Eda (`/yandex-eda/mcp`) and Uzum Tezkor (`/uzum-tezkor/mcp`): the same tools, different restaurants.

Made up for the course project. The policy that counts is in the registry, not here. The chat offers
only `read` tools until confirmations (003) are ready. Port 8080, health at `/healthz`, every call
needs `Authorization: Bearer $MCP_AUTH_TOKEN`.

| Tool | Policy | What it does |
|---|---|---|
| `search_restaurants` | read | who delivers a dish, the nearest first |
| `get_menu` | read | the whole menu with prices |
| `order_status` | read | where an order is |
| `create_order` | write | orders food |

Dishes are found in Uzbek, Russian and English: see `fixtures/tashkent/dishes.json`.

```bash
uv run pytest
```
