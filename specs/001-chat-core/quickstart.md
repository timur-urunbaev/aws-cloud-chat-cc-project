# Quickstart: Chat Core (local)

1. Docker must be running. No keys are needed: the default is `LLM_PROVIDER=mock`.
2. `docker compose run --rm --build chat-api alembic upgrade head`
3. `docker compose up -d chat-api`. Changes in `app/` are picked up at once; run with `--build` after a change of
   dependencies. It also starts `registry-api` (port 8001), `mcp-taxi`, `mcp-food` and `mcp-billing`; the tools are known after a few seconds.
   The website: `./scripts/web-local.sh` (with `--claude` for real replies), see `web/README.md`.
4. Locally, auth uses `AUTH_MODE=dev`; the service refuses to start with it in AWS. Works already:
   ```bash
   curl -H "Authorization: Bearer $(./scripts/dev-token.sh alice)" localhost:8000/api/me
   ```
   API docs: <http://localhost:8000/api/docs>. Tests: `cd services/chat-api && uv run pytest`.
5. Smoke test:
   ```bash
   TOKEN=$(./scripts/dev-token.sh alice)
   CID=$(curl -s -XPOST -H "Authorization: Bearer $TOKEN" localhost:8000/api/conversations | jq -r .id)
   curl -N -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
     -d '{"text":"Salom! Chorsuga taksi qancha turadi?"}' \
     localhost:8000/api/conversations/$CID/messages
   ```
   Expect `message_start`, `status`, `delta`… `done` events.
   With Claude instead of the mock (costs about $0.001 a message): put the key into `ANTHROPIC_API_KEY` in your shell,
   then `LLM_PROVIDER=anthropic docker compose up -d chat-api`.
6. Fallback check (after T032): `LLM_PRIMARY_FORCE_FAIL=1` → events include `provider_fallback`.
