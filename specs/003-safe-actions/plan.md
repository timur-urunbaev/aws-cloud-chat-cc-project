# Implementation Plan: Safe Actions

**Branch**: `003-safe-actions` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

A policy engine inside `chat-api` evaluates every tool call through a fixed pipeline
(schema → service → permission → limits → rate → confirmation). Write/payment calls
become pending confirmations in Valkey bound to user and args hash; confirm/reject
endpoints resume the orchestrator. Permissions are per user/service/action in
PostgreSQL with safe defaults and are edited in Settings (004).

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, jsonschema, redis-py, SQLAlchemy

**Storage**: PostgreSQL (`tool_calls`, `audit_log`, `user_service_settings`), Valkey (pending, idempotency, limits)

**Testing**: pytest unit tests per pipeline stage; property tests (hypothesis) for args hashing; E4 attack suite in `tests/security/`

**Target Platform**: part of chat-api on ECS Fargate

**Performance Goals**: policy evaluation ≤ 5 ms

**Constraints**: no auto-approve; card fields only from validated args

## Constitution Check

| Principle | Status | Note |
|---|---|---|
| IV. Safety outside model | PASS | This feature implements it |
| V. Least privilege | PASS | audit_log append-only DB grants |
| VI. Observability | PASS | Confirmation and block metrics |
| VIII. Measured | PASS | E4 suite |

## Project Structure

```text
services/chat-api/app/safety/
├── pipeline.py        # ordered checks, returns Allow | Block(reason) | NeedsConfirmation
├── permissions.py     # defaults, load/merge user permissions
├── limits.py          # tool, user, daily limits
├── confirmations.py   # pending store, args hash (canonical JSON sha256), confirm/reject
├── idempotency.py
├── wrap.py            # tagged tool_result wrapper
└── audit.py
services/chat-api/app/api/tool_calls.py
services/chat-api/tests/security/   # E4 scenarios
```

## Complexity Tracking

No violations.
