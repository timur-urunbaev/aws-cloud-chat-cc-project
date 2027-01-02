#!/usr/bin/env bash
# The whole chat on this computer, at http://localhost:5173. Ctrl+C stops the site.
#   scripts/web-local.sh            test replies, free
#   scripts/web-local.sh --claude   real Claude, about $0.001 a message. Needs an AWS login: the key is read from there.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

docker info >/dev/null 2>&1 || { echo "Start Docker Desktop first." >&2; exit 1; }

export LLM_PROVIDER=mock ANTHROPIC_API_KEY=
if [ "${1:-}" = "--claude" ]; then
  ANTHROPIC_API_KEY="$(aws secretsmanager get-secret-value --secret-id xop/llm/anthropic --region ap-south-1 \
    --query SecretString --output text)" || { echo "Sign in to AWS first: aws login" >&2; exit 1; }
  LLM_PROVIDER=anthropic
fi

docker compose build --quiet
docker compose run --rm -T chat-api alembic upgrade head
docker compose up -d --wait chat-api
cd web
[ -d node_modules ] || npm ci
exec npm run dev
