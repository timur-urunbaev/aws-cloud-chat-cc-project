---
description: "Tasks for 003-safe-actions"
---

# Tasks: Safe Actions

**Input**: `specs/003-safe-actions/`

**Tests**: Mandatory, written first (constitution IV, VIII).

**Owner**: Kamilla; Timur reviews security and IAM side.

## Phase 1: Foundational

- [ ] T001 Migration: audit_log + append-only grants for app role
- [ ] T002 [P] Permission defaults table from `contracts/permissions.md` in `app/safety/permissions.py`
- [ ] T003 [P] Canonical JSON + args hash helper with property tests

## Phase 2: User Story 1 - Confirm order/payment (P1) 🎯 MVP

- [ ] T004 [P] [US1] Tests: no execution before confirm; double confirm = one execution; expiry after TTL
- [ ] T005 [US1] Pending store + `confirmation_required` event builder from validated args in `app/safety/confirmations.py`
- [ ] T006 [US1] `POST /tool-calls/{id}/confirm|reject`, `GET /tool-calls?status=pending` in `app/api/tool_calls.py`
- [ ] T007 [US1] Resume orchestrator after decision (new SSE stream) in `app/orchestrator/loop.py`
- [ ] T008 [US1] Idempotency store and key generation in `app/safety/idempotency.py`

## Phase 3: User Story 2 - Permissions (P1)

- [ ] T009 [P] [US2] Tests: disabled action → blocked without card; over max → blocked; change applies next message
- [ ] T010 [US2] Pipeline stages service/permission/limits in `app/safety/pipeline.py`
- [ ] T011 [US2] Permissions API via registry `PUT /services/{slug}/settings` (validate action keys) + cache invalidation
- [ ] T012 [US2] Localized block explanations returned to the model

## Phase 4: User Story 3 - Limits & attacks (P2)

- [ ] T013 [P] [US3] E4 suite: injection in restaurant description, foreign tool_call_id, replay, limit overflow, args swap in `tests/security/`
- [ ] T014 [US3] Daily payment limit + payment rate limit in `app/safety/limits.py`
- [ ] T015 [US3] Tagged tool_result wrapper + system prompt rule in `app/safety/wrap.py`
- [ ] T016 [US3] Audit writer for all decisions; PaymentsBlocked / Confirmations metrics

## Phase 5: Polish

- [ ] T017 [P] `docs/security.md`: pipeline diagram, threat table, shared responsibility
- [ ] T018 Export E4 results table to `experiments/E4/results.md`

## Dependencies

- Needs 001 (loop, SSE) and 002 (tool_calls, settings). UI parts (cards, Settings) are in 004.
