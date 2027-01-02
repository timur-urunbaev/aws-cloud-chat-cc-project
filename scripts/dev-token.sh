#!/usr/bin/env bash
# Prints a token for the local chat-api: scripts/dev-token.sh alice [--admin]
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
docker compose exec -T chat-api python -m api_common.dev_token "$@"
