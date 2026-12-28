---
description: "Tasks for 002-mcp-services"
---

# Tasks: Local Services via MCP

**Input**: `specs/002-mcp-services/`

**Tests**: Included (contract, SSRF matrix, tool visibility).

**Owner**: Kamilla (servers, registry, executor); Timur (Service Connect, Spot, SG, task roles in 005).

## Phase 1: Setup

- [ ] T001 [P] Create `services/mcp-common` with FastMCP app factory, fixture loader, deterministic id helper
- [ ] T002 [P] Create `fixtures/tashkent/` JSON: districts, landmarks (Chorsu, Amir Temur sq., Tashkent City), restaurants + menus, utility providers, Ucell tariffs, products
- [ ] T003 [P] Scaffold `services/registry-api` (FastAPI, shares DB models package)

## Phase 2: Foundational

- [ ] T004 Alembic migration: services, mcp_servers, mcp_tools, user_service_settings, tool_calls
- [ ] T005 Seed migration for the 8 services (names uz/ru/en, categories, logos, colors)
- [ ] T006 [P] MCP client wrapper (Streamable HTTP, 5 s timeout, auth header from secret) in `services/chat-api/app/tools/mcp_client.py`
- [ ] T007 [P] Schema adapter MCP → Anthropic/OpenAI tool format with namespacing in `app/tools/adapter.py`

## Phase 3: User Story 1 - Model uses a service (P1) 🎯 MVP

- [ ] T008 [P] [US1] Unit tests for `mcp-taxi` tools via in-memory MCP client
- [ ] T009 [US1] `services/mcp-taxi` (yandex-go): estimate_fare, book_ride, ride_status, cancel_ride, scooters_nearby, transit_route
- [ ] T010 [US1] Executor: parallel read calls, timeout → structured error, tool_calls persistence in `app/tools/executor.py`
- [ ] T011 [US1] Wire tool steps into orchestrator loop (001 T021) with `tool_call`/`tool_result`/`status` SSE events
- [ ] T012 [US1] ToolLatency / ToolErrors EMF metrics by service and tool

**Checkpoint (M1)**: "Chorsuga taksi qancha?" answered via estimate_fare in AWS.

## Phase 4: User Story 2 - Full demo (P1)

- [ ] T013 [P] [US2] `services/mcp-food` with `/yandex-eda/mcp` and `/uzum-tezkor/mcp`
- [ ] T014 [P] [US2] `services/mcp-billing` with `/uzum-bank/mcp` and `/ucell/mcp` (incl. disabled-by-default installment and card-limit tools)
- [ ] T015 [US2] Scripted demo test (uz/ru/en) asserting tool sequence and policies in `tests/e2e/test_demo.py`
- [ ] T016 [US2] Idempotency: deterministic ids from key; retry test returns same id

## Phase 5: User Story 3 - Register without redeploy (P2)

- [ ] T017 [P] [US3] SSRF test matrix (private IPs, IPv6 ULA, metadata IP, DNS rebinding, file://, http://) in `services/registry-api/tests/test_ssrf.py`
- [ ] T018 [P] [US3] Contract tests vs `contracts/registry-api.openapi.yaml`
- [ ] T019 [US3] URL validation + allow-list of Service Connect names in `app/ssrf.py`
- [ ] T020 [US3] Discovery: tools/list, JSON Schema validation, default policies from annotations, store disabled in `app/discovery.py`
- [ ] T021 [US3] Admin endpoints servers/tools CRUD + refresh with diff
- [ ] T022 [US3] Health-check background task (60 s, unhealthy after 3 fails) in `app/health.py`
- [ ] T023 [US3] Cache invalidation (`tools:version` bump) in `app/cache.py`
- [ ] T024 [US3] `services/mcp-commerce` (yandex-lavka, yandex-dostavka, uzum-market) deployed but NOT seeded, for the live registration demo
- [ ] T025 [US3] `docs/connect-your-mcp-server.md` guide for companies

## Phase 6: User Story 4 - User enables services (P2)

- [ ] T026 [P] [US4] Test: disabled service tools absent from captured LLM request
- [ ] T027 [US4] `GET /services` with `q` prefix search and user flags; `PUT /services/{slug}/settings`
- [ ] T028 [US4] `mentioned_services` hint → prioritize those tools and add a short system note

## Phase 7: Polish

- [ ] T029 [P] Output size cap (256 KB) and truncation logging
- [ ] T030 [P] README per mock server with tool table

## Dependencies

- Depends on 001 Phase 2 and T021. Write/payment execution depends on 003.
- Service Connect, Fargate Spot capacity provider and SGs come from 005.
