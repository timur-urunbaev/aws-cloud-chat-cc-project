# Implementation Plan: Local Services via MCP

**Branch**: `002-mcp-services` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

`registry-api` (FastAPI) owns the service catalogue, MCP server records, tool schemas
and policies in PostgreSQL, health-checks servers and caches the effective tool list
in Valkey. `chat-api` gets the user's tool list from the cache, converts MCP schemas
to provider tool definitions and executes calls through an MCP client over
Streamable HTTP via ECS Service Connect. Four mock MCP servers (FastMCP) serve
eight branded services from deterministic Tashkent fixtures.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, `mcp` Python SDK (FastMCP server + client, Streamable HTTP), jsonschema, httpx, SQLAlchemy 2, redis-py

**Storage**: PostgreSQL (registry tables, tool_calls), Valkey (tool list cache `tools:user:{id}`, `tools:version`)

**Testing**: pytest; MCP in-memory client for server unit tests; contract tests for registry OpenAPI; SSRF test matrix

**Target Platform**: ECS Fargate ARM64; MCP servers on Fargate Spot behind Service Connect (`http://mcp-taxi:8080/...`)

**Project Type**: web-services

**Performance Goals**: read tool p95 ≤ 300 ms; registry tool list from cache ≤ 10 ms

**Constraints**: MCP servers have no DB access and no internet egress need; only chat-api and registry-api SGs may reach them

**Scale/Scope**: 4 mock servers, 8 services, ~35 tools

## Constitution Check

| Principle | Status | Note |
|---|---|---|
| II. AWS-native | PASS | Service Connect, Fargate Spot |
| IV. Safety outside model | PASS | Policies in registry, not in prompts |
| V. Least privilege | PASS | MCP task roles have no secrets except their own auth token; SG chain |
| VII. Stateless | PASS | Streamable HTTP stateless mode |
| VIII. Measured | PASS | ToolLatency/ToolErrors metrics feed E1, E6 |

## Project Structure

```text
services/api-common/    # both APIs: config, auth, DB models, errors, logs, metrics, Valkey,
                        # mcp.py (Streamable HTTP client, 5 s timeout, auth header)
services/registry-api/
├── app/{main.py, services.py (catalogue, user settings, effective tools),
│        discovery.py (tools/list + schema validation),
│        health.py (background task), cache.py}   # later: ssrf.py, servers.py, tools.py
└── tests/                                        # the migrations are those of chat-api
services/chat-api/app/tools/
├── catalog.py      # effective tool list from registry-api, names for the model
└── executor.py     # parallel read execution, hands write/payment to 003
services/mcp-common/    # app factory, token check, fixtures loader, deterministic ids
services/mcp-taxi/      # yandex-go
services/mcp-food/      # yandex-eda, uzum-tezkor (path prefixes)
services/mcp-billing/   # uzum-bank, ucell
services/mcp-commerce/  # yandex-lavka, yandex-dostavka, uzum-market (P3)
fixtures/tashkent/      # places, metro; later restaurants, menus, providers, products (JSON)
```

Without `registry-api` the chat goes on without tools. A request without tools holds no calls of
earlier turns: their results are sent as text. Otherwise Claude (Haiku 5.5) answered such a
question with nothing at all.

**Structure Decision**: One container image per mock server; services inside a server are mounted under path prefixes so the registry treats each service as its own MCP endpoint.

Note on idempotency in stateless mocks: mocks derive order/payment ids deterministically from `idempotency_key` (hash), so a retry returns the same result without shared state.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Separate `registry-api` service | Admin API and health checks scale and deploy independently; separate IAM role | Merging into chat-api is the fallback if time runs out |
| 4th mock server `mcp-commerce` | Live "register without redeploy" demo | Re-registering an existing server would not prove onboarding |
