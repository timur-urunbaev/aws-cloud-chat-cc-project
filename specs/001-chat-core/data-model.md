# Data Model: Chat Core

PostgreSQL 16. All ids are UUID v7. Timestamps are `timestamptz`.

## users
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| cognito_sub | text UNIQUE NOT NULL | from JWT `sub` |
| display_name | text | |
| language | text CHECK in ('uz','ru','en') DEFAULT 'uz' | UI + default reply language |
| role | text CHECK in ('user','admin') DEFAULT 'user' | from `cognito:groups` |
| created_at | timestamptz | |

## conversations
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK users ON DELETE CASCADE | |
| title | text | auto-generated after first exchange, unless the user has renamed it |
| summary | text | one line, for history cards |
| status | text ('active','deleted') | soft delete |
| tokens_total | int DEFAULT 0 | of its replies, for the per-conversation budget |
| created_at, updated_at | timestamptz | index (user_id, updated_at DESC) |

## messages
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| conversation_id | uuid FK | index (conversation_id, created_at) |
| role | text ('user','assistant','tool') | |
| content | jsonb | text blocks / tool_use / tool_result |
| language | text | detected |
| provider | text NULL | 'anthropic','openai','mock' |
| model | text NULL | |
| tokens_in, tokens_out, tokens_cached | int DEFAULT 0 | |
| cost_usd | numeric(12,6) DEFAULT 0 | |
| status | text ('complete','interrupted','failed') | |
| request_id | text | correlates with logs |
| created_at | timestamptz | |

## llm_calls
Model calls that are not a reply, but cost money.

| column | type | notes |
|---|---|---|
| id | uuid PK | |
| conversation_id | uuid FK | |
| purpose | text ('title') | |
| provider, model | text | |
| tokens_in, tokens_out, tokens_cached | int DEFAULT 0 | |
| cost_usd | numeric(12,6) DEFAULT 0 | |
| created_at | timestamptz | |

## provider_prices
| column | type | notes |
|---|---|---|
| provider, model | text, PK together with valid_from | |
| usd_per_mtok_in, usd_per_mtok_out, usd_per_mtok_cached | numeric | seeded by migration; verify current prices before E3 |
| valid_from | date | |

## Valkey keys (ephemeral)
| key | TTL | purpose |
|---|---|---|
| `rl:user:{id}:{minute}` | 120 s | rate limit counter |
| `stream:active:{conversation_id}` | 30 s, renewed every 2 s while the reply runs | message id; prevents parallel streams (409). `cancelled` tells the task that writes the reply to stop |
| `cb:{provider}` | 60 s | circuit breaker failures/state |

Entities for the registry, tool calls, permissions and audit are in
`specs/002-mcp-services/data-model.md` and `specs/003-safe-actions/data-model.md`.
