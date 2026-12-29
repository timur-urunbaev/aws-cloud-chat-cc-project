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

## chat-api and registry-api

| Variable | Source | Notes |
|---|---|---|
| `AUTH_MODE` | env | `cognito` in AWS, `dev` locally |
| `COGNITO_ISSUER` | env | keys at `<issuer>/.well-known/jwks.json` |
| `COGNITO_CLIENT_ID` | env | must match the token's `client_id` / `aud` |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME` | env | TLS required |
| `DB_PASSWORD` | secret | not rotated automatically, read at start |
| `VALKEY_HOST`, `VALKEY_PORT` | env | |
| `VALKEY_TLS`, `VALKEY_CLUSTER` | env | both `true` in AWS: use `RedisCluster` |
| `INTERNAL_API_TOKEN` | secret | `chat-api` sends it as a bearer token to `/api/registry/internal/*`; `registry-api` rejects calls without it |
| `MCP_TOKEN_PREFIX` | env | `xop-dev/mcp/`. The token of `mcp-taxi` is the secret `xop-dev/mcp/mcp-taxi` |

MCP tokens are read at run time with `secretsmanager:GetSecretValue`, allowed only
under this prefix. Seed `mcp_servers.auth_secret_arn` with the secret **name**: the API
accepts it, while the ARN changes each time the environment is recreated. The token of
a server registered live must be stored under the same prefix.

## chat-api only

| Variable | Source | Notes |
|---|---|---|
| `LLM_PROVIDER` | env | `mock` or `anthropic` (OpenAI is the fallback) |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | secret | absent when `LLM_PROVIDER=mock` |
| `REGISTRY_URL` | env | `http://registry-api:8000/api/registry` |

## registry-api only

| Variable | Source | Notes |
|---|---|---|
| `MCP_INTERNAL_HOSTS` | env | comma-separated Service Connect names, the SSRF allow-list |

## MCP servers

| Variable | Source | Notes |
|---|---|---|
| `MCP_AUTH_TOKEN` | secret | the only bearer token the server accepts |
