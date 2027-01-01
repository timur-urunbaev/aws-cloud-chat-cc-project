# Quickstart: Chat Core (local)

1. Docker must be running. No keys are needed: the default is `LLM_PROVIDER=mock`.
2. `docker compose run --rm --build chat-api alembic upgrade head`
3. `docker compose up -d chat-api`. Changes in `app/` are picked up at once; run with `--build` after a change of
   dependencies. `mcp-taxi`, `registry-api` and `web` follow with 002 and 004.
4. Locally, auth uses `AUTH_MODE=dev`; the service refuses to start with it in AWS. Works already:
   ```bash
   curl -H "Authorization: Bearer $(./scripts/dev-token.sh alice)" localhost:8000/api/me
   ```
   API docs: <http://localhost:8000/api/docs>. Tests: `cd services/chat-api && uv run pytest`.
5. Smoke test (after T022 and T026):
   ```bash
   TOKEN=$(./scripts/dev-token.sh alice)
   CID=$(curl -s -XPOST -H "Authorization: Bearer $TOKEN" localhost:8000/api/conversations | jq -r .id)
   curl -N -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
     -d '{"text":"Salom! Chorsuga taksi qancha turadi?"}' \
     localhost:8000/api/conversations/$CID/messages
   ```
   Expect `message_start`, `status`, `delta`… `done` events.
6. Fallback check: `LLM_PRIMARY_FORCE_FAIL=1` → events include `provider_fallback`.
