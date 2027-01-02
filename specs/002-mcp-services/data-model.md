# Data Model: Local Services via MCP

## services
| column | type | notes |
|---|---|---|
| slug | text PK | `yandex-go`, `uzum-bank`, … |
| name_uz, name_ru, name_en | text | |
| category | text | transport, food, groceries, delivery, marketplace, payments, telecom |
| logo_url | text | S3/CloudFront path |
| accent_color | text | for Home cards |
| mcp_server_id | uuid FK mcp_servers | |
| enabled | bool | global switch |
| sort_order | int | Home and suggestions order |

## mcp_servers
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| name | text UNIQUE | |
| url | text | `http://mcp-food:8080/yandex-eda/mcp` or external HTTPS |
| transport | text DEFAULT 'streamable-http' | |
| auth_secret | text NULL | name of the secret under `MCP_TOKEN_PREFIX`, never the value |
| health | text ('unknown','healthy','unhealthy') | |
| consecutive_failures | int | |
| last_refreshed_at, last_checked_at | timestamptz | |
| created_by | uuid FK users | admin |

## mcp_tools
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| server_id | uuid FK | |
| service_slug | text FK services | |
| name | text | namespaced `{service_slug}.{tool}`; UNIQUE |
| description | text | |
| input_schema | jsonb NULL | validated JSON Schema; NULL: the server does not offer the tool now, so it is hidden |
| annotations | jsonb | MCP hints (readOnlyHint, destructiveHint) — advisory only |
| policy | text ('read','write','payment') | authoritative, set by admin |
| max_amount_uzs | bigint NULL | for payment tools |
| enabled | bool | |

## user_service_settings
| column | type | notes |
|---|---|---|
| user_id | uuid FK | PK with service_slug |
| service_slug | text FK | |
| enabled | bool DEFAULT true | |
| permissions | jsonb | per-action toggles, defined in 003 |

## tool_calls
| column | type | notes |
|---|---|---|
| id | uuid PK | also `tool_call_id` in SSE |
| message_id | uuid FK messages | |
| user_id | uuid FK | |
| tool_name | text | |
| policy | text | snapshot |
| args | jsonb | validated |
| args_hash | text | sha256 of canonical JSON |
| status | text ('pending_confirmation','confirmed','executed','rejected','expired','failed','blocked') | |
| idempotency_key | text UNIQUE | |
| result_summary | jsonb | truncated |
| latency_ms | int | |
| error | text NULL | |
| created_at, updated_at | timestamptz | |

Valkey: `tools:user:{user_id}:{version}` (effective list, TTL 300 s), `tools:version` (bumped on
every change of the registry or of a user's settings, so older lists are never read again).
