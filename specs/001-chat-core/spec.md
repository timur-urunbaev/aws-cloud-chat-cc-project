# Feature Specification: Chat Core (multilingual streaming chat with external LLMs)

**Feature Branch**: `001-chat-core`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "A signed-in user chats with Xop in Uzbek, Russian or English. The answer streams token by token from an external LLM (Claude Haiku 5.5 primary, gpt-6-luna fallback) and the platform switches providers automatically when one fails. Conversations are saved and tokens/cost are tracked per message."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask a question and get a streamed answer (Priority: P1)

A signed-in user opens a new chat, types a message in Uzbek, Russian or English and
sees the assistant's reply appear progressively, in the same language. While the
assistant is thinking or calling tools, the Xop mascot's eyes look left and right;
when the reply is complete they return to the centre.

**Why this priority**: This is the minimum product. Without it nothing else can be demonstrated.

**Independent Test**: Sign in, send "Salom! Toshkentda bugun ob-havo qanday?" and observe a streamed Uzbek reply; works with MockProvider and with a real provider.

**Acceptance Scenarios**:

1. **Given** a signed-in user with an empty chat, **When** they send a message, **Then** the first token of the reply appears within 3 s (real provider, p95) and the full reply is persisted with role, tokens, cost and provider.
2. **Given** the user writes in Russian, **When** the reply streams, **Then** it is in Russian unless the user explicitly asked for another language.
3. **Given** a reply is streaming, **When** 15 s pass without a token, **Then** the client still receives a heartbeat and the stream is not cut by CloudFront or the ALB.
4. **Given** the assistant is in a busy state (thinking or tool call), **When** the client receives `status` events, **Then** the mascot animation is on; on `done` it stops.

---

### User Story 2 - Continue and manage conversations (Priority: P2)

The user sees their past conversations (title, short summary, date), opens one and
continues it with full context, renames or deletes it.

**Why this priority**: Needed for a believable product and for the mobile Home history cards, but the demo works without it.

**Independent Test**: Create two conversations, reload the page, open the first one, ask a follow-up that depends on earlier context.

**Acceptance Scenarios**:

1. **Given** a user with previous conversations, **When** they open the list, **Then** they see only their own conversations, newest first, with an auto-generated title and one-line summary.
2. **Given** an opened conversation, **When** the user sends a follow-up, **Then** the model receives the last N messages as context.
3. **Given** a conversation, **When** the user deletes it, **Then** it disappears from the list and its messages are no longer returned by the API.

---

### User Story 3 - Automatic fallback between LLM providers (Priority: P2)

If the primary provider times out, returns 5xx or 429, the platform transparently
answers using the fallback provider and records which provider answered.

**Why this priority**: Core cloud-resilience story for the course (experiment E2c).

**Independent Test**: Configure an invalid Anthropic key in a test environment; messages still get answers from OpenAI and the `provider` field and `LLMFallback` metric reflect it.

**Acceptance Scenarios**:

1. **Given** the primary provider fails, **When** a message is sent, **Then** the user receives a complete answer from the fallback with no visible error and at most +2 s latency.
2. **Given** the primary fails 5 times within 60 s, **When** further messages arrive, **Then** the circuit opens and requests go straight to the fallback for 30 s before a half-open probe.
3. **Given** both providers fail, **When** a message is sent, **Then** the user sees a localized error with a retry button and nothing is charged twice.

---

### User Story 4 - Token and cost accounting (Priority: P3)

Every assistant message records input, output and cached tokens and their USD cost
per provider/model; the admin can see totals per day and per model.

**Why this priority**: Required for experiment E3 and cost reporting; invisible to end users.

**Independent Test**: Send 10 messages, query the cost endpoint and CloudWatch `CostUSD` metric; totals match the provider usage fields × price table.

**Acceptance Scenarios**:

1. **Given** a completed reply, **When** it is persisted, **Then** tokens_in/out/cached and cost_usd are stored and an EMF metric is emitted.
2. **Given** a conversation exceeds the per-conversation token budget, **When** the user sends another message, **Then** the request is refused with a localized "limit reached" message.

### Edge Cases

- User closes the tab mid-stream: generation is cancelled server-side within 5 s and partial output is saved with status `interrupted`.
- Same user sends a second message while one is streaming: the second is rejected with 409 until the first finishes or is cancelled.
- Expired or forged JWT: 401, no LLM call.
- Rate limit exceeded (per user, per minute): 429 with `Retry-After`.
- Mixed-language input (Uzbek in Latin and Cyrillic, Russian words inside Uzbek): reply follows the dominant language; Uzbek replies use Latin script by default.
- Provider returns an empty or truncated stream: treat as failure and fall back once.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST authenticate every API call with a Cognito-issued JWT validated against the pool JWKS.
- **FR-002**: System MUST stream assistant replies over SSE using the event types defined in `contracts/sse-events.md`.
- **FR-003**: System MUST send an SSE heartbeat comment at least every 15 s.
- **FR-004**: System MUST expose busy states (`thinking`, `calling_tool`, `waiting_confirmation`, `writing`) as `status` events so the UI can drive the mascot animation.
- **FR-005**: System MUST support `uz`, `ru`, `en`, take the profile language as default and answer in the language of the user's message.
- **FR-006**: System MUST call LLMs only through the `LLMProvider` interface with Anthropic, OpenAI and Mock adapters.
- **FR-007**: System MUST fall back to the secondary provider on timeout (first token > 10 s), 5xx or 429, with a circuit breaker (5 failures / 60 s → open 30 s).
- **FR-008**: System MUST persist users, conversations and messages in PostgreSQL and load the last N = 20 messages as context.
- **FR-009**: System MUST record tokens in/out/cached, cost_usd, provider and model per assistant message and emit them as EMF metrics.
- **FR-010**: System MUST use provider prompt caching for the system prompt and tool schemas.
- **FR-011**: System MUST enforce a per-user rate limit (default 20 messages/min) using a Valkey counter, and a per-conversation token budget (default 200k tokens: input, output and cached) using the total stored with the conversation. The reply that crosses the budget is still finished; the next message is refused.
- **FR-012**: System MUST let users list, rename and delete their own conversations and MUST NOT expose other users' data.
- **FR-013**: System MUST generate a short title and one-line summary for each conversation after the first exchange.
- **FR-014**: System MUST cap the orchestrator loop at 6 tool steps per user message (tool execution itself is specified in 002/003).

### Key Entities

- **User**: Cognito `sub`, display name, preferred language, role (user/admin).
- **Conversation**: owner, title, summary, timestamps, status.
- **Message**: conversation, role (user/assistant/tool), content, language, tokens, cost, provider, model, status.
- **ProviderPrice**: provider, model, price per 1M input/output/cached tokens, valid_from.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: p95 time to first token ≤ 3 s with the real primary provider; ≤ 500 ms platform overhead with MockProvider.
- **SC-002**: With the primary provider disabled, 100 % of test messages still receive an answer.
- **SC-003**: 95 % of 30 test prompts per language (uz/ru/en) are answered in the expected language.
- **SC-004**: Recorded cost per message deviates ≤ 1 % from provider-reported usage × price table.
- **SC-005**: No request from user A can read or modify user B's conversations (verified by automated tests).

## Assumptions

- Claude Haiku 5.5 is primary, gpt-6-luna is fallback, Claude Sonnet 5.5 is used only for quality comparison in E3.
- Users sign up via Cognito Managed Login with email; no phone/SMS login in v1.
- Message history retention is unlimited for the course; data localization law compliance is out of scope.
- Tool calling details, registry and confirmations are specified in `002-mcp-services` and `003-safe-actions`; this feature provides the loop and streaming.
