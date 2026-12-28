# Implementation Plan: Chat Core

**Branch**: `001-chat-core` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

A stateless FastAPI service `chat-api` authenticates users by Cognito JWT, stores
conversations in RDS PostgreSQL, keeps rate limits and caches in ElastiCache
Serverless (Valkey), and streams replies over SSE. LLM access goes through an
`LLMProvider` abstraction (Anthropic primary, OpenAI fallback, Mock for load tests)
with a circuit breaker. Tokens and cost are tracked per message and emitted as
CloudWatch EMF metrics.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, uvicorn, sse-starlette, Pydantic v2, SQLAlchemy 2 (async, asyncpg), Alembic, redis-py (asyncio, TLS), anthropic SDK, openai SDK, python-jose/pyjwt (JWKS), aws-embedded-metrics, structlog

**Storage**: RDS for PostgreSQL 16 (db.t4g.micro), ElastiCache Serverless for Valkey

**Testing**: pytest, pytest-asyncio, httpx AsyncClient, testcontainers (Postgres, Valkey), schemathesis for contract tests against `contracts/chat-api.openapi.yaml`

**Target Platform**: Linux ARM64 container on ECS Fargate (Graviton), behind internal ALB ← CloudFront VPC origin

**Project Type**: web-service (part of monorepo)

**Performance Goals**: 200 concurrent streams across ≤ 10 tasks (0.5 vCPU / 1 GB each); platform overhead ≤ 500 ms before first token

**Constraints**: SSE heartbeat 15 s; ALB idle timeout 300 s; stateless tasks; no secrets in env files or images

**Scale/Scope**: course demo + load test (≤ 200 virtual users), 3 languages

## Constitution Check

| Principle | Status | Note |
|---|---|---|
| I. Model-as-a-Service | PASS | Only external APIs + MockProvider |
| II. AWS-native | PASS | ECS Fargate, RDS, Valkey, Cognito |
| III. IaC | PASS | Service defined via `infra/modules/ecs-service` (005) |
| IV. Safety outside model | PASS | Loop delegates side effects to policy engine (003) |
| V. Least privilege | PASS | Own task role; reads only LLM key secrets |
| VI. Observability | PASS | EMF: LLMLatency, TTFT, TokensIn/Out/Cached, CostUSD, ActiveStreams, LLMFallback |
| VII. Stateless | PASS | State in Postgres/Valkey only |
| VIII. Measured | PASS | Feeds E1, E2c, E3 |

## Project Structure

### Documentation (this feature)

```text
specs/001-chat-core/
├── spec.md
├── plan.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── chat-api.openapi.yaml
│   └── sse-events.md
└── tasks.md
```

### Source Code (repository root)

```text
services/chat-api/
├── app/
│   ├── main.py                # FastAPI app, routers, lifespan
│   ├── config.py              # pydantic-settings, secrets from env (valueFrom)
│   ├── auth/jwt.py            # Cognito JWKS validation, user upsert
│   ├── api/conversations.py   # CRUD
│   ├── api/messages.py        # POST message → SSE stream
│   ├── orchestrator/loop.py   # prompt build, LLM call, tool steps (hooks for 002/003)
│   ├── orchestrator/prompt.py # system prompt per language, context window
│   ├── llm/base.py            # LLMProvider protocol, StreamChunk, Usage
│   ├── llm/anthropic.py
│   ├── llm/openai.py
│   ├── llm/mock.py            # configurable latency/tokens
│   ├── llm/router.py          # primary/fallback + circuit breaker
│   ├── billing/pricing.py     # ProviderPrice lookup, cost calc
│   ├── limits/ratelimit.py    # Valkey counters
│   ├── db/models.py, db/session.py
│   └── telemetry/metrics.py, telemetry/logging.py
├── migrations/                # Alembic
├── tests/{unit,contract,integration}/
└── Dockerfile                 # ARM64, non-root
docker-compose.yml             # postgres, valkey, chat-api, registry-api, mcp-* for local dev
```

**Structure Decision**: Monorepo with one folder per service under `services/`; migrations for all tables live in `services/chat-api/migrations` and run as a one-off ECS task in the deploy pipeline.

## Complexity Tracking

No violations.
