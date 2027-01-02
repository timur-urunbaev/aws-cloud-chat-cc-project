# Implementation Plan: Xop Web Client

**Branch**: `004-web-ui` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

React + Vite + TypeScript SPA with Tailwind design tokens from the mockups, TanStack
Query for REST, a small SSE-over-fetch client for streaming, `oidc-client-ts` for
Cognito PKCE, i18next for uz/ru/en. Built in CI, synced to S3, CloudFront
invalidation on deploy.

## Technical Context

**Language/Version**: TypeScript 6, Node 24 (build only)

**Primary Dependencies**: React 19, Vite, Tailwind CSS 4, TanStack Query, wouter, oidc-client-ts, i18next, react-markdown, Radix UI (dropdown). Own SSE parser; the mascot is animated in CSS

**Storage**: none (tokens in memory + refresh via Cognito; after a reload the Cognito session cookie signs in again)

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
│   ├── theme.css                 # colors, glass-input style, Manrope, mascot animation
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
