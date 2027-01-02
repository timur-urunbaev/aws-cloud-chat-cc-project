# mcp-billing

Mocks of Uzum Bank (`/uzum-bank/mcp`) and Ucell (`/ucell/mcp`). No real accounts, cards or payments.

Made up for the course project. The policy that counts is in the registry, not here. The chat offers
only `read` tools until confirmations (003) are ready. Port 8080, health at `/healthz`, every call
needs `Authorization: Bearer $MCP_AUTH_TOKEN`.

| Service | Tool | Policy | What it does |
|---|---|---|---|
| uzum-bank | `list_providers` | read | companies whose bills can be paid |
| uzum-bank | `get_debt` | read | how much is due on an account |
| uzum-bank | `get_balance` | read | cards and the money on them |
| uzum-bank | `pay_bill` | payment, max 1 000 000 UZS | pays a bill |
| uzum-bank | `transfer_p2p` | payment, max 500 000 UZS | sends money to a card |
| uzum-bank | `apply_installment`, `change_card_limit` | payment, disabled | show permissions in 003 |
| ucell | `get_balance` | read | money and internet left |
| ucell | `list_tariffs` | read | tariffs and packages |
| ucell | `top_up` | payment, max 200 000 UZS | tops up a number |
| ucell | `activate_package` | write | adds an internet package |

```bash
uv run pytest
```
