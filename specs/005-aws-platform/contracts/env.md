# Contract: Environment Variables

Set by Terraform (`infra/envs/dev/services.tf`), read by the services. Change this
file first, then the code on both sides.

## All services

| Variable | Example | Notes |
|---|---|---|
| `ENVIRONMENT` | `dev` | |
| `PORT` | `8000` | 8000 for `chat-api` and `registry-api`, 8080 for MCP servers |

Every service answers `GET /healthz` with 200 and without touching the database.
`chat-api` also answers `GET /api/healthz`: the ALB does not rewrite paths.

## Images

CI builds and deploys a service as soon as `services/<name>/Dockerfile` exists. Until
then AWS runs a stub.

- The build context is the **repository root**: write `COPY services/chat-api/ ./`.
  Only `services/` and `fixtures/` are available (`.dockerignore`).
- Base image `python:3.12-slim`, ARM64, a non-root user. ECS runs the health check with
  the `python` of the image.
- Start the server with `CMD` in exec form (`["uvicorn", ...]`), so that it receives
  SIGTERM and stops at once instead of being killed after the timeout.
- Migrations: `alembic upgrade head` runs in the `chat-api` image before any service is
  updated, once `services/chat-api/alembic.ini` exists. `alembic` must be on `PATH`, and
  the default work directory must contain `alembic.ini`. The old version runs on the
  new schema for a few minutes, so a migration must not break it.

## chat-api and registry-api

| Variable | Source | Notes |
|---|---|---|
| `AUTH_MODE` | env | `cognito` in AWS, `dev` locally |
| `COGNITO_ISSUER` | env | keys at `<issuer>/.well-known/jwks.json` |
| `COGNITO_CLIENT_ID` | env | must match `client_id` of the token; the APIs accept only access tokens, not id tokens |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME` | env | TLS required, checked against the RDS certificates in the image. `DB_TLS=false` only locally |
| `DB_PASSWORD` | secret | not rotated automatically, read at start |
| `VALKEY_HOST`, `VALKEY_PORT` | env | |
| `VALKEY_TLS`, `VALKEY_CLUSTER` | env | both `true` in AWS: use `RedisCluster` |
| `INTERNAL_API_TOKEN` | secret | `chat-api` sends it as a bearer token to `/api/registry/internal/*`; `registry-api` rejects calls without it |
| `AWS_EMF_ENVIRONMENT`, `AWS_EMF_NAMESPACE` | env | read by `aws-embedded-metrics`, see Metrics |
| `MCP_TOKEN_PREFIX` | env | `xop-dev/mcp/`. The token of `mcp-taxi` is the secret `xop-dev/mcp/mcp-taxi` |

MCP tokens are read at run time with `secretsmanager:GetSecretValue`, allowed only
under this prefix. `mcp_servers.auth_secret` holds the **name** below the prefix (`mcp-taxi`):
the ARN changes each time the environment is recreated. The token of a server registered
live must be stored under the same prefix. Locally there are no secrets: with
`MCP_AUTH_TOKEN` set, that token is sent to every server.

## chat-api only

| Variable | Source | Notes |
|---|---|---|
| `LLM_PROVIDER` | env | `mock` or `anthropic` (OpenAI is the fallback) |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | secret | absent when `LLM_PROVIDER=mock`; OpenAI comes with 001 T030 |
| `REGISTRY_URL` | env | `http://registry-api:8000/api/registry` |

## registry-api only

| Variable | Source | Notes |
|---|---|---|
| `MCP_INTERNAL_HOSTS` | env | comma-separated Service Connect names, the SSRF allow-list |

## MCP servers

| Variable | Source | Notes |
|---|---|---|
| `MCP_AUTH_TOKEN` | secret | the only bearer token the server accepts |

## Metrics

`aws-embedded-metrics` prints metrics to stdout as JSON, one line each, and CloudWatch
turns them into metrics. Keep `AWS_EMF_ENVIRONMENT=local`: on ECS the library otherwise
sends them to an agent that does not exist, and they are lost.

The dashboard and the alarms find a metric only with exactly these names and dimension
sets. Call `set_dimensions(...)`, which also removes the default dimensions of the
library. `environment` is the value of `ENVIRONMENT`.

| Metric | Unit | Dimension sets |
|---|---|---|
| `CostUSD` | None | `[environment]`, `[environment, provider]`, `[environment, provider, model]` |
| `TokensIn`, `TokensOut`, `TokensCached` | Count | `[environment, provider]` |
| `LLMLatency`, `TTFT` | Milliseconds | `[environment, provider]` |
| `LLMFallback` | Count | `[environment]` |
| `ActiveStreams` | Count | `[environment]`, once a minute from every task, also when 0 |
| `ToolLatency` | Milliseconds | `[environment, service]`, `[environment, service, tool]` |
| `ToolErrors` | Count | `[environment, service]`, `[environment, service, tool]` |
| `ConfirmationsRequested`, `ConfirmationsAccepted`, `PaymentsBlocked` | Count | `[environment]` |

Every new combination of values is a metric that costs money: never use user,
conversation or request ids as dimensions. They belong in the log line.

A chat stream must send its response headers at once, before the first token. The p95
alarm measures the time to the headers.

## Web app

CI builds the app as soon as `web/package.json` exists: `npm ci`, `npm run build`, output
in `web/dist`. It needs `package-lock.json` and the Node version in `engines.node`. These
variables are set during the build and end up in the public bundle:

| Variable | Notes |
|---|---|
| `VITE_COGNITO_ISSUER` | |
| `VITE_COGNITO_CLIENT_ID` | |
| `VITE_COGNITO_LOGIN_URL` | address of the Cognito login page |

The API has the same origin: use relative paths (`/api/...`).
