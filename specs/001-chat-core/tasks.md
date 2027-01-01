---
description: "Tasks for 001-chat-core"
---

# Tasks: Chat Core

**Input**: `specs/001-chat-core/` (spec.md, plan.md, data-model.md, contracts/)

**Tests**: Included. Contract tests and security tests are required by the constitution (principle VIII).

**Owner**: Timur (since 2027-01-01).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [X] T001 Create monorepo skeleton: `services/`, `web/`, `infra/`, `loadtest/`, `docs/`, `.github/workflows/`, `specs/`
- [X] T002 Initialize `services/chat-api` with uv/pyproject (FastAPI, SQLAlchemy, Alembic, redis, anthropic, openai, sse-starlette, aws-embedded-metrics)
  - `anthropic`, `openai` and `sse-starlette` are added with the code that uses them (T019, T022, T030).
- [X] T003 [P] Configure ruff, mypy, pytest, pre-commit in `services/chat-api/pyproject.toml`
  - No pre-commit: `.github/workflows/ci.yml` runs the same checks.
- [X] T004 [P] Write `docker-compose.yml` with postgres:16, valkey:8, chat-api (hot reload)
- [X] T005 [P] ARM64 non-root `services/chat-api/Dockerfile` on python:3.12-slim

## Phase 2: Foundational

- [X] T006 Settings via pydantic-settings in `app/config.py` (secrets read from env injected by ECS `valueFrom`)
- [X] T007 Async DB session + SQLAlchemy models for users, conversations, messages, provider_prices in `app/db/`
- [X] T008 Alembic initial migration + seed provider_prices in `migrations/`
- [X] T009 [P] Cognito JWKS validation + user upsert dependency in `app/auth/jwt.py` (dev mode with static JWKS)
- [X] T010 [P] Structured JSON logging with request_id/conversation_id middleware in `app/telemetry/logging.py`
- [X] T011 [P] EMF metrics helper in `app/telemetry/metrics.py`
- [X] T012 [P] Valkey client (TLS in AWS) and rate limiter in `app/limits/ratelimit.py`
  - The limiter is ready and tested; T022 calls it.
- [X] T013 `/healthz` endpoint without DB dependency
- [X] T014 `LLMProvider` protocol, `StreamChunk`, `Usage` types in `app/llm/base.py`
- [X] T015 [P] `MockProvider` with configurable latency, token count and failure injection in `app/llm/mock.py`

**Checkpoint**: service boots locally and in ECS, authenticates, health check green.

## Phase 3: User Story 1 - Streamed answer (P1) 🎯 MVP

### Tests (write first)
- [ ] T016 [P] [US1] Contract test POST `/conversations/{id}/messages` event order per `contracts/sse-events.md` in `tests/contract/test_sse.py`
- [ ] T017 [P] [US1] Integration test: heartbeat arrives when Mock latency is 20 s in `tests/integration/test_heartbeat.py`
- [ ] T018 [P] [US1] Language test: uz/ru/en prompts with Mock echo-language mode in `tests/integration/test_language.py`

### Implementation
- [ ] T019 [P] [US1] `AnthropicProvider` with streaming, tool-use passthrough and prompt caching in `app/llm/anthropic.py`
- [ ] T020 [US1] System prompt per language + context window (last 20 messages) in `app/orchestrator/prompt.py`
- [ ] T021 [US1] Orchestrator loop skeleton with status events and 6-step cap in `app/orchestrator/loop.py`
- [ ] T022 [US1] SSE endpoint with heartbeat, cancel-on-disconnect, 409 on parallel stream in `app/api/messages.py`
- [ ] T023 [US1] Persist user + assistant messages with tokens/cost in `app/api/messages.py`
- [ ] T024 [US1] Emit LLMLatency, TTFT, TokensIn/Out/Cached, ActiveStreams metrics

**Checkpoint (M1)**: in AWS through ALB, message → LLM → streamed answer.

## Phase 4: User Story 2 - Conversations (P2)

- [ ] T025 [P] [US2] Authorization tests: user A cannot read/modify user B's conversations in `tests/integration/test_isolation.py`
- [ ] T026 [US2] CRUD endpoints list/create/get/rename/delete in `app/api/conversations.py`
- [ ] T027 [US2] Title + one-line summary generation after first exchange (cheap model call, async)
- [X] T028 [US2] `GET/PATCH /me` with language preference

## Phase 5: User Story 3 - Provider fallback (P2)

- [ ] T029 [P] [US3] Tests: primary 5xx/429/timeout → fallback; circuit opens after 5 failures in `tests/unit/test_router.py`
- [ ] T030 [P] [US3] `OpenAIProvider` (gpt-6-luna) with tool calling in `app/llm/openai.py`
- [ ] T031 [US3] Router + circuit breaker state in Valkey in `app/llm/router.py`
- [ ] T032 [US3] `provider_fallback` SSE event + `LLMFallback` metric; both-fail error path

## Phase 6: User Story 4 - Cost accounting (P3)

- [ ] T033 [P] [US4] Unit tests for cost calculation incl. cached tokens in `tests/unit/test_pricing.py`
- [ ] T034 [US4] (Haiku: ×5 above 100k prompt tokens, cache writes ×1.25) Pricing service in `app/billing/pricing.py`; CostUSD EMF metric by provider/model
- [ ] T035 [US4] Per-conversation token budget check (429 + localized message)
- [ ] T036 [US4] `GET /admin/usage` (admins group only)

## Phase 7: Polish

- [ ] T037 [P] OpenAPI generated from FastAPI matches `contracts/chat-api.openapi.yaml` (CI diff check)
- [ ] T038 [P] `quickstart.md` validated on a clean machine
- [ ] T039 Structured error codes and localized messages (uz/ru/en) table in `app/i18n/errors.py`

## Dependencies & Execution Order

- Phase 2 blocks all stories. US1 blocks the orchestrator hooks used by 002 and 003.
- US2, US3, US4 are independent after US1.
- Infra for running in AWS comes from `005-aws-platform` (T-platform tasks), developed in parallel by Timur.
