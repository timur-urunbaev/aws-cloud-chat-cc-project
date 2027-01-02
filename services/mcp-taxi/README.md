# mcp-taxi

A mock of Yandex Go as an MCP server (Streamable HTTP, stateless). Prices, drivers and times are
made up, but the same input always gives the same answer.

- Address: `/yandex-go/mcp`, port 8080. Health: `/healthz`.
- Every call needs `Authorization: Bearer $MCP_AUTH_TOKEN`.

| Tool | Policy | What it does |
|---|---|---|
| `estimate_fare` | read | price, minutes until the car arrives, distance |
| `ride_status` | read | where an ordered taxi is |
| `scooters_nearby` | read | the three nearest scooters |
| `transit_route` | read | the way by metro and on foot |
| `book_ride` | write | orders a taxi |
| `cancel_ride` | write | cancels it |

The policy that counts is in the registry, not here. The chat offers only `read` tools until
confirmations (003) are ready.

```bash
uv run pytest
```
