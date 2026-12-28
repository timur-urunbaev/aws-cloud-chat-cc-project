# Data Model: Safe Actions

Uses `tool_calls` and `user_service_settings` from 002.

## audit_log (PostgreSQL, append-only)
| column | type | notes |
|---|---|---|
| id | bigserial PK | |
| at | timestamptz | |
| user_id | uuid | |
| tool_call_id | uuid NULL | |
| event | text | allowed, blocked, confirmation_requested, confirmed, rejected, expired, executed, failed, permission_changed |
| reason | text NULL | block reason |
| details | jsonb | args hash, amount, service |
| request_id | text | |

App DB role has INSERT/SELECT only on audit_log (no UPDATE/DELETE).

## Valkey
| key | TTL | value |
|---|---|---|
| `pending:{tool_call_id}` | 300 s | `{user_id, args_hash, tool, display}` |
| `idem:{idempotency_key}` | 24 h | stored result |
| `paylimit:{user_id}:{yyyymmdd}` | 48 h | sum of executed payments (UZS) |
| `rl:pay:{user_id}:{minute}` | 120 s | payment tool rate limit (default 5/min) |
