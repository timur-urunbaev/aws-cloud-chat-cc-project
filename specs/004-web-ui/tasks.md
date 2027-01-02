---
description: "Tasks for 004-web-ui"
---

# Tasks: Xop Web Client

**Owner**: Timur (decided 2027-01-02).

**State**: the chat itself works. What needs the services (002) or confirmations (003) is open: T004, T010 tool rows,
T012-T018, T021, T023.

## Phase 1: Setup

- [X] T001 Vite + React + TS project in `web/`, ESLint, Prettier, Vitest, Playwright
- [X] T002 [P] Design tokens and Tailwind config from mockups in `web/src/theme.css` (Tailwind 4 is configured in CSS)
- [X] T003 [P] i18n setup with uz/ru/en resource files
- [ ] T004 [P] Export service logos into `web/public/logos/` (check Lavka vs Ucell)

## Phase 2: Foundational

- [X] T005 Cognito PKCE login/logout/refresh in `web/src/auth/` (dev mode against static token)
- [X] T006 API client + SSE-over-fetch parser (events, heartbeats, abort) in `web/src/api/`
- [X] T007 [P] `Mascot` component with idle/busy/reduced-motion states

## Phase 3: User Story 1 - Chat (P1) 🎯 MVP

- [X] T008 [P] [US1] Unit tests for SSE parser and chat store state transitions
- [X] T009 [US1] Chat page: message list (plain assistant text, user dark boxes), glass input, send/cancel
- [ ] T010 [US1] Tool rows and status → mascot wiring (the mascot is done; tool rows follow with 002)
- [X] T011 [US1] Error/retry handling; Playwright e2e desktop + mobile

## Phase 4: User Story 2 - Confirmation cards (P1)

- [ ] T012 [P] [US2] Tests: double click sends one request; expiry disables buttons
- [ ] T013 [US2] `ConfirmationCard` + confirm/reject calls + stream resume
- [ ] T014 [US2] Reload restores pending cards via `GET /tool-calls?status=pending_confirmation`

## Phase 5: User Story 3 - Suggestions & service search (P2)

- [ ] T015 [P] [US3] Curated suggestions per service × language in `web/src/i18n/suggestions.*.json`
- [ ] T016 [US3] Mobile: 1–2 chips + menu button → vertical list
- [ ] T017 [US3] Desktop: 3 chips + "…" → horizontal big cards on scroll/click
- [ ] T018 [US3] `/` and `@` service search with keyboard navigation; mention chips → `mentioned_services`

## Phase 6: User Story 4 - Home & history (P2)

- [X] T019 [US4] Mobile Home: greeting + mascot, glass search bar, service shortcut cards, stacked history cards (the service cards follow with 002)
- [X] T020 [US4] Desktop sidebar history with rename/delete

## Phase 7: User Story 5 - Settings (P2)

- [ ] T021 [US5] Settings → Services: toggles + Permissions dropdown per action with max amount
- [X] T022 [US5] Language switch, sign out
- [ ] T023 [US5] Admin Integrations page: register server, review tools, set policies, enable

## Phase 8: Polish

- [ ] T024 [P] axe + Lighthouse CI budget (axe is done)
- [ ] T025 [P] Visual review against mockups (1440 / 390) with Timur
- [ ] T026 Deploy job: build → `aws s3 sync` → CloudFront invalidation (in 005 workflow)

## Dependencies

- Needs 001 contracts (can start with mocked SSE), 002 `/services`, 003 confirmation endpoints.
