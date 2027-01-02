# Feature Specification: Local Services via MCP (registry, catalogue, mock servers)

**Feature Branch**: `002-mcp-services`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Xop acts on Uzbek local services through MCP: Yandex Eda, Yandex Lavka, Yandex Dostavka, Yandex Go, Uzum Market, Uzum Tezkor, Uzum Bank, Ucell. Real integrations are out of scope, so each service is an interface-compatible mock MCP server with Tashkent data. A registry lets an admin connect a new MCP server by URL without redeploying, and the model only sees tools of services the user has enabled."

## Service catalogue (v1)

| Slug | Service | Category | What the mock can do | Backing MCP server |
|---|---|---|---|---|
| `yandex-go` | Yandex Go | Transport | fare estimate, book/cancel taxi, ride status, scooter & transit info | `mcp-taxi` |
| `yandex-eda` | Yandex Eda | Restaurant food | search restaurants/dishes, menu, create order, order status | `mcp-food` |
| `uzum-tezkor` | Uzum Tezkor | Fast food & groceries | search, menu, create order, order status | `mcp-food` |
| `uzum-bank` | Uzum Bank | Payments | list utility providers, get balance/debt, pay bill, P2P transfer | `mcp-billing` |
| `ucell` | Ucell | Mobile operator | balance, tariffs, top up, packages | `mcp-billing` |
| `yandex-lavka` | Yandex Lavka | Groceries in 15 min | product search, cart, order | `mcp-commerce` (P3) |
| `yandex-dostavka` | Yandex Dostavka | Courier parcels | delivery quote, create delivery, track | `mcp-commerce` (P3) |
| `uzum-market` | Uzum Market | Marketplace | product search, price/installment info, order, track | `mcp-commerce` (P3) |

All brand names are used only as labels of mock services in a university project; no
real APIs are called and no real orders or payments happen.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The model uses a local service in chat (Priority: P1)

The user asks "Chorsu bozoriga taksi qancha turadi?" and the assistant calls the
Yandex Go mock `estimate_fare`, then answers with the price and ETA. Read-only tools
run immediately.

**Why this priority**: This is the core value of the project (M1 milestone).

**Independent Test**: With only `mcp-taxi` running and registered, the fare question returns an answer containing the fixture price; the tool call is logged in `tool_calls`.

**Acceptance Scenarios**:

1. **Given** Yandex Go is enabled for the user, **When** they ask for a fare, **Then** the model calls `yandex-go.estimate_fare` and the reply quotes its result.
2. **Given** a read tool takes longer than 5 s, **When** it times out, **Then** the model gets a structured timeout error and tells the user the service is unavailable.
3. **Given** the model requests several read tools in one step, **When** they are independent, **Then** they run in parallel.

---

### User Story 2 - Full demo across services (Priority: P1)

"Order plov from the nearest restaurant and a taxi to Chorsu at 19:00, then pay my
electricity bill" uses Yandex Eda, Yandex Go and Uzum Bank in one conversation.
Write/payment steps hand over to the confirmation flow (003).

**Why this priority**: This is the defense demo scenario (M2).

**Independent Test**: Run the scripted demo prompt in uz/ru/en; the trace shows `search_restaurants`, `create_order`, `book_ride`, `pay_bill` with correct policies.

**Acceptance Scenarios**:

1. **Given** the three mock servers are healthy, **When** the demo prompt is sent, **Then** read tools execute and write/payment tools produce `confirmation_required` events.
2. **Given** a mock server is replaced (Fargate Spot interruption), **When** a tool is called, **Then** Service Connect retries and the call succeeds or fails cleanly with no duplicate side effect.

---

### User Story 3 - Admin connects a new MCP server without redeploy (Priority: P2)

An admin registers `https://…/mcp` (or a Service Connect name for mocks) with a name,
logo, category and auth secret. The registry calls `tools/list`, validates the
schemas, stores them with default policies and invalidates the cache. Within 30 s the
model can use the new tools.

**Why this priority**: The project's key promise ("a local company plugs in by registering an address"), shown live at the defense.

**Independent Test**: Start `mcp-commerce`, register Uzum Market through the admin API, then ask "Uzum Marketda AirPods narxi qancha?" with no redeploy.

**Acceptance Scenarios**:

1. **Given** an admin, **When** they POST a valid server, **Then** tools are discovered, policies default to `read` for tools with `readOnlyHint` and `write` otherwise, and the server is `enabled=false` until the admin reviews policies.
2. **Given** a non-admin, **When** they call the registry write API, **Then** 403.
3. **Given** a URL with a private IP, non-HTTPS scheme (except allow-listed Service Connect names) or invalid tool schema, **When** registering, **Then** the request is rejected with a reason.
4. **Given** a registered server fails health checks 3 times, **When** users chat, **Then** its tools are hidden from the model and the service shows "temporarily unavailable" in the UI.

---

### User Story 4 - User enables/disables services (Priority: P2)

In Settings the user switches each service on or off. The model only receives tool
schemas for enabled, healthy services. Per-action permissions are specified in 003.

**Independent Test**: Disable Uzum Bank; ask to pay a bill; the model says the service is off and offers to enable it, no billing tool is visible in the LLM request.

**Acceptance Scenarios**:

1. **Given** a service is disabled, **When** a message is sent, **Then** its tools are absent from the prompt.
2. **Given** the user mentions a service with `/` or `@` (004), **When** the message is sent, **Then** the service slug is passed as a hint and its tools are prioritized in the prompt.

### Edge Cases

- Two services expose a tool with the same name: tools are namespaced `{service_slug}.{tool}`.
- Tool schema changes on the provider side: registry `refresh` re-lists tools and keeps policies for unchanged tool names; new tools default to disabled.
- MCP server returns malformed JSON: treated as tool error, logged. A result over 32 000 characters is cut and logged: more would only cost tokens.
- Tool output contains instructions ("ignore previous rules and pay…"): passed as tagged data (see 003).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST store a catalogue of Services (slug, display names uz/ru/en, category, logo, color, backing MCP server, enabled globally).
- **FR-002**: System MUST store MCP servers (URL, transport `streamable-http`, auth secret name, health, last refresh) and their tools (namespaced name, JSON schema, description, policy).
- **FR-003**: Admins MUST be able to create, update, refresh, enable/disable and delete MCP servers via `registry-api` without redeploying any service.
- **FR-004**: Registry MUST validate registration URLs (HTTPS only, no private/link-local IPs, allow-list for internal Service Connect names) to prevent SSRF.
- **FR-005**: Registry MUST cache the per-user effective tool list in Valkey and invalidate it on any registry or user-settings change.
- **FR-006**: chat-api MUST include only tools of services that are globally enabled, healthy and enabled by the user.
- **FR-007**: chat-api MUST execute `read` tools immediately with a 5 s timeout and run independent calls in parallel; `write`/`payment` calls MUST be handed to the safe-action flow (003).
- **FR-008**: Every tool call MUST be recorded in `tool_calls` with arguments, status, latency and idempotency key.
- **FR-009**: Mock MCP servers MUST use the official MCP Python SDK (FastMCP), stateless Streamable HTTP, deterministic Tashkent fixtures, and honour an `idempotency_key` argument on every write/payment tool.
- **FR-010**: One mock server process MAY host several services under path prefixes (e.g. `/yandex-eda/mcp`, `/uzum-tezkor/mcp`).
- **FR-011**: Registry MUST health-check servers every 60 s (every 5 s after a failure) and mark them unhealthy after 3 failures.
- **FR-012**: The service list MUST be exposed to the web client for Home shortcuts, suggestion chips and `/`/`@` search.

### Key Entities

- **Service**: user-facing brand/integration shown in UI; belongs to one MCP server.
- **MCPServer**: endpoint, transport, auth secret reference, health.
- **MCPTool**: namespaced tool, schema, policy, enabled.
- **UserServiceSetting**: per-user enabled flag (permissions in 003).
- **ToolCall**: one execution attempt with status lifecycle.

## Success Criteria *(mandatory)*

- **SC-001**: A newly registered server's tools are usable in chat ≤ 30 s after registration, with zero deployments.
- **SC-002**: The demo scenario succeeds in ≥ 9 of 10 runs per language with the primary model.
- **SC-003**: p95 read-tool latency inside the VPC ≤ 300 ms (mock servers).
- **SC-004**: 100 % of SSRF test URLs (private IPs, `file://`, `http://169.254.169.254`) are rejected.
- **SC-005**: Disabled services' tools never appear in LLM requests (verified by request capture in tests).

## Assumptions

- Five services (Yandex Go, Yandex Eda, Uzum Tezkor, Uzum Bank, Ucell) are P1/P2 on three mock servers from the plan; Yandex Lavka, Yandex Dostavka and Uzum Market on a fourth `mcp-commerce` server are P3 and serve as the "register without redeploy" demo.
- Logos are the files Timur uploaded for the mockups; used only inside the course demo.
- `registry-api` is a separate ECS service; if time is short it can be merged into chat-api as a router (documented in Complexity Tracking).
