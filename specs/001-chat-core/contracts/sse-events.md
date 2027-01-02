# SSE Event Contract (chat-api → web)

`POST /api/conversations/{id}/messages` responds with `Content-Type: text/event-stream`.
Each event has `event:` and a JSON `data:` line. Heartbeats are comment lines `: ping` every 15 s.

| event | data | UI behaviour |
|---|---|---|
| `message_start` | `{message_id, provider, model}` | create assistant bubble |
| `status` | `{state: "thinking"\|"calling_tool"\|"waiting_confirmation"\|"writing", service?, tool?}` | mascot eyes look left/right (see note) |
| `delta` | `{text}` | append text |
| `tool_call` | `{tool_call_id, service, tool, policy, args_preview}` | show compact "using Yandex Go…" row |
| `tool_result` | `{tool_call_id, ok, summary}` | collapse row with result |
| `confirmation_required` | `{tool_call_id, service, action, amount?, currency?, recipient?, fields[], expires_at}` | render confirmation card (003) |
| `provider_fallback` | `{from, to, reason}` | optional subtle badge |
| `usage` | `{tokens_in, tokens_out, tokens_cached, cost_usd}` | admin/debug only |
| `error` | `{code, message_localized, retryable}` | error bubble with retry |
| `done` | `{message_id, status}` | mascot eyes return to centre |

Note on the mascot: the animation runs from the first `status` event until `done`
(states `thinking`, `calling_tool`, `waiting_confirmation`); during `writing` the
UI may keep it or stop it, decided in 004 (default: stop when text starts).

Ordering: `message_start` → (`status` | `tool_call` | `tool_result` | `confirmation_required` | `delta`)* → `usage`? → `done`. `error` may replace `done`.

`done.status` is `complete` or `interrupted` (after `POST …/cancel`, within about 2 s). If the client closes the
connection, the reply stops too; what was written is saved as `interrupted`. Error codes: `llm_unavailable`, `internal`,
`refused` (the model declined: not retryable).
Errors before the stream starts are plain JSON `{code, message}`: 401, 404, 409, 422, 429. A 429 is `rate_limited`
(with `Retry-After`) or `budget_exceeded` (this conversation is full: offer a new one).

To repeat a question after a lost connection or a failed reply, send it again with the same `id`: it is saved once. Of
several replies to one question only the last counts. A 409 right after a lost connection means that the server has not
noticed it yet: wait a second and repeat.

The title and the summary of a new conversation appear 1-3 s after the first `done`. There is no event for them: load
`GET /conversations` again.
