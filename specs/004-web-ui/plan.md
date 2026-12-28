# Implementation Plan: Xop Web Client

**Branch**: `004-web-ui` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

React + Vite + TypeScript SPA with Tailwind design tokens from the mockups, TanStack
Query for REST, a small SSE-over-fetch client for streaming, `oidc-client-ts` for
Cognito PKCE, i18next for uz/ru/en. Built in CI, synced to S3, CloudFront
invalidation on deploy.

## Technical Context

**Language/Version**: TypeScript 5, Node 22 (build only)

**Primary Dependencies**: React 19, Vite, Tailwind CSS, TanStack Query, oidc-client-ts, i18next, @microsoft/fetch-event-source (or own parser), Framer Motion (mascot), Radix UI primitives (dropdown, switch)

**Storage**: none (tokens in memory + refresh via Cognito)

**Testing**: Vitest + Testing Library; Playwright e2e (desktop 1440, mobile 390) against chat-api with MockProvider; axe accessibility checks

**Target Platform**: modern mobile and desktop browsers

**Project Type**: SPA

**Performance Goals**: JS bundle ≤ 250 KB gzip initial; Lighthouse ≥ 90

**Constraints**: same-origin `/api`; dark theme tokens; glass only on inputs

## Constitution Check

| Principle | Status | Note |
|---|---|---|
| II. AWS-native | PASS | S3 + CloudFront OAC |
| IV. Safety outside model | PASS | Cards render validated payload only |
| VI. Observability | PASS | Client errors → `/api/client-log` (sampled) |

## Project Structure

```text
web/
├── src/
│   ├── theme/tokens.ts           # colors, radii, glass-input style, Manrope
│   ├── auth/                     # oidc-client-ts setup
│   ├── api/{client.ts, sse.ts}   # fetch wrapper, SSE parser with heartbeat handling
│   ├── i18n/{uz,ru,en}.json
│   ├── components/
│   │   ├── Mascot.tsx            # idle | busy (eyes loop), reduced-motion variant
│   │   ├── ChatInput.tsx         # glass input, / and @ trigger, mention chips
│   │   ├── ServiceSearch.tsx
│   │   ├── Suggestions/{MobileList.tsx, DesktopChips.tsx, DesktopCards.tsx}
│   │   ├── MessageList.tsx, ToolRow.tsx, ConfirmationCard.tsx
│   │   └── ServiceLogo.tsx
│   ├── pages/{Home.tsx, Chat.tsx, Settings.tsx, Integrations.tsx}
│   └── state/chatStore.ts
├── public/logos/                 # service logos
└── tests/{unit,e2e}/
```

## Complexity Tracking

No violations.
