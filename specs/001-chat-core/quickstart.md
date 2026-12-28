# Quickstart: Chat Core (local)

1. `cp .env.example .env` and set `LLM_PROVIDER=mock` (no keys needed) or put dev keys for Anthropic/OpenAI.
2. `docker compose up -d postgres valkey` then `docker compose run --rm chat-api alembic upgrade head`.
3. `docker compose up chat-api mcp-taxi registry-api web`.
4. Locally, auth uses `AUTH_MODE=dev` (static dev JWKS); in AWS it is always Cognito.
5. Smoke test:
   ```bash
   TOKEN=$(./scripts/dev-token.sh alice)
   CID=$(curl -s -XPOST -H "Authorization: Bearer $TOKEN" localhost:8000/api/conversations | jq -r .id)
   curl -N -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
     -d '{"text":"Salom! Chorsuga taksi qancha turadi?"}' \
     localhost:8000/api/conversations/$CID/messages
   ```
   Expect `message_start`, `status`, `delta`… `done` events.
6. Fallback check: `LLM_PRIMARY_FORCE_FAIL=1` → events include `provider_fallback`.
