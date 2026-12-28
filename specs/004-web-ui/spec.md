# Feature Specification: Xop Web Client (desktop + mobile web)

**Feature Branch**: `004-web-ui`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Implement the Xop chat UI from the mockups (https://claude.ai/artifact/N3WVMD94CHfwrxgwuxjtk2): dark theme, mascot whose eyes move while the bot is busy, mobile Home with service shortcut cards and history cards, desktop chat with sidebar, suggestion chips above the input, quick service search with / (mobile) and @ (desktop), confirmation cards, and Settings with per-service toggles and permissions."

## Design baseline (from the mockups, current version)

- **Name**: Xop. **Font**: Manrope. **Theme**: dark only in v1.
- **Palette**: warm dark grays `#1F1E1D` (background), `#262624` (surfaces), `#30302E` (raised); violet `#7B5CFF` only for the mascot, bot-reply markers, send button, toggles and headline accent.
- **Glass**: inner-glow glass (inner violet radial) ONLY on input fields (Home search, new-chat bar, chat input). Everything else solid gray. No background glows. Assistant replies are plain text; user messages sit in dark boxes.
- **Mascot**: four-lobed blob with googly eyes. Idle: eyes centred. Busy (thinking, calling a tool, waiting for confirmation): eyes look left and right in a loop.
- **Services**: Yandex Eda, Yandex Lavka, Yandex Dostavka, Yandex Go, Uzum Market, Uzum Tezkor, Uzum Bank, Ucell, with their logos (Lavka and Ucell logos are easy to mix up; verify).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Chat with streaming and mascot (Priority: P1)

User signs in via Cognito Managed Login, lands on chat, types a message and watches the
reply stream; the mascot's eyes move while the bot is busy; tool usage appears as compact
rows ("Yandex Go · estimating fare…").

**Why this priority**: MVP surface for every other feature.

**Independent Test**: Against chat-api with MockProvider, send a message and verify streaming, mascot state changes and tool rows on desktop and a 390 px mobile viewport.

**Acceptance Scenarios**:

1. **Given** SSE `status` events, **When** state is thinking/calling_tool/waiting_confirmation, **Then** the mascot eyes animation runs; on `done` (or first `delta`, see FR-004) eyes return to centre.
2. **Given** the network drops mid-stream, **When** the connection is lost, **Then** the UI shows a retry option and does not duplicate the user message.
3. **Given** `prefers-reduced-motion`, **When** busy, **Then** the mascot uses a subtle non-moving indicator instead.

---

### User Story 2 - Confirmation cards (Priority: P1)

Write/payment actions show a card with service logo, title, fields, amount, expiry and
Confirm / Cancel. After decision the card collapses to its result.

**Independent Test**: Trigger `pay_bill` with the mock; confirm; one result row; reload page and pending cards reappear.

**Acceptance Scenarios**:

1. **Given** `confirmation_required`, **When** rendered, **Then** only payload fields are shown (no model text inside the card).
2. **Given** a double click on Confirm, **When** requests are sent, **Then** the button is disabled while its request runs and only one confirmation is sent.
3. **Given** expiry passes, **When** the card is still open, **Then** it shows "expired" and buttons are disabled.

---

### User Story 3 - Suggestions and quick service search (Priority: P2)

Above the input the user sees suggestion chips "Service · request".
- **Mobile**: closed state shows 1–2 one-line chips; a small menu button opens a VERTICAL list, one full suggestion per row. No horizontal scrolling on mobile.
- **Desktop**: 3 compact chips + a "…" chip; scrolling the row right or clicking "…" expands into big cards that scroll horizontally.
- Typing `/uzum` (mobile) or `@uzum` (desktop) opens a filtered service list; picking one inserts a service mention and passes `mentioned_services` to the API.

**Independent Test**: On mobile viewport type "/yan" → list shows Yandex Eda, Lavka, Dostavka, Go; pick Go → mention chip in input; send → request body contains `mentioned_services: ["yandex-go"]`.

**Acceptance Scenarios**:

1. **Given** a disabled service, **When** it appears in search, **Then** it is shown greyed with "Enable in Settings".
2. **Given** keyboard use on desktop, **When** the @ list is open, **Then** arrow keys + Enter select, Esc closes.

---

### User Story 4 - Mobile Home and history (Priority: P2)

Mobile Home shows a greeting with the mascot, the glass search/new-chat bar, bright
service shortcut cards, and conversation history as stacked cards with title + summary
that expand on scroll. Desktop shows history in the sidebar.

**Independent Test**: With 5 conversations, mobile Home lists them as cards; tapping opens the chat; a service card starts a new chat with that service mentioned.

---

### User Story 5 - Settings: services and permissions (Priority: P2)

Settings → Services lists every service with logo, on/off toggle and a "Permissions"
dropdown with per-action toggles and optional max amount (from 003 contract). Also
language (O'zbek / Русский / English) and sign-out.

**Independent Test**: Turn off Uzum Bank "Installment / credit"; reload; the setting persists; a chat request for installments is blocked.

### Edge Cases

- Long service names in uz/ru: chips truncate with ellipsis; full text in list.
- Very long assistant replies: virtualized message list, auto-scroll only when the user is at the bottom.
- RTL not required. Uzbek Latin is default UI script.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Client MUST be a static SPA deployed to S3 and served through CloudFront on the same domain as `/api/*` (no CORS).
- **FR-002**: Client MUST authenticate with Cognito Managed Login (authorization code + PKCE) and refresh tokens silently.
- **FR-003**: Client MUST consume SSE via `fetch` streaming (to send the Authorization header) and handle all events in 001 `contracts/sse-events.md`.
- **FR-004**: Mascot MUST animate (eyes left↔right loop, ~1.2 s period) from the first busy `status` until text starts streaming or `done`.
- **FR-005**: UI MUST localize all strings in uz, ru, en; language from `/me`, switchable in Settings.
- **FR-006**: Suggestions MUST follow the mobile (vertical list) and desktop (chips + "…" → horizontal big cards) behaviours above; breakpoint 768 px.
- **FR-007**: `/` (mobile) and `@` (desktop) MUST open service search backed by `GET /api/registry/services?q=`.
- **FR-008**: Confirmation cards MUST disable their own button while the request runs; no artificial delays.
- **FR-009**: Settings MUST edit service enabled flags and permissions via `PUT /api/registry/services/{slug}/settings`.
- **FR-010**: Admin users MUST see an "Integrations" page to register an MCP server and edit tool policies (002 US3).
- **FR-011**: UI MUST meet WCAG AA contrast on the dark palette and be keyboard navigable on desktop.

## Success Criteria *(mandatory)*

- **SC-001**: Lighthouse performance ≥ 90 and accessibility ≥ 90 on mobile profile.
- **SC-002**: First contentful paint ≤ 1.5 s from Tashkent via CloudFront (measured in E5).
- **SC-003**: Visual match with mockups approved by Timur on desktop 1440 px and mobile 390 px.
- **SC-004**: All demo flows (chat, confirm, settings change, admin registration) complete without page reload.

## Assumptions

- Suggestions in v1 are a curated static list per service and language, optionally re-ranked by recent usage; no LLM-generated suggestions.
- No native mobile app; mobile = responsive web.
