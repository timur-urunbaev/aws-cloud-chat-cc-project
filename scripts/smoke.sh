#!/usr/bin/env bash
# Checks a running environment from outside: smoke.sh [url]
# With XOP_TOKEN (a Cognito access token) also sends one chat message.
set -euo pipefail

URL="${1:-$(terraform -chdir="$(dirname "$0")/../infra/envs/dev" output -raw app_url)}"
failed=0

check() {
  if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: expected $2, got $3"; failed=1; fi
}
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$@"; }

check "healthz" 200 "$(code "$URL/api/healthz")"
check "no token" 401 "$(code "$URL/api/me")"
check "bad token" 401 "$(code -H 'Authorization: Bearer x.y.z' "$URL/api/me")"
# Open on purpose with ENVIRONMENT=local.
[[ $URL == http://localhost* ]] || check "API docs are closed" 404 "$(code "$URL/api/docs")"

if [ -n "${XOP_TOKEN:-}" ]; then
  # From a file, so that the token is not in the process list.
  auth() { printf 'header = "Authorization: Bearer %s"\n' "$XOP_TOKEN"; }
  check "profile" 200 "$(code --config <(auth) "$URL/api/me")"
  id=$(curl -sf --config <(auth) -X POST "$URL/api/conversations" | jq -r .id)
  events=$(curl -sN --max-time 60 --config <(auth) -H 'Content-Type: application/json' \
    -d '{"text": "Salom!"}' "$URL/api/conversations/$id/messages")
  check "chat reply" "done" "$(grep '^event: ' <<<"$events" | tail -1 | cut -c8-)"
  check "delete" 204 "$(code --config <(auth) -X DELETE "$URL/api/conversations/$id")"
else
  echo "skip  chat: XOP_TOKEN is not set"
fi
exit "$failed"
