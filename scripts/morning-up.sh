#!/usr/bin/env bash
# Creates the dev environment and waits until the API answers.
# Billing starts here: about $0.19 an hour.
# shellcheck source=scripts/dev_env.sh
. "$(dirname "$0")/dev_env.sh"
parse_args "$@"
stay_awake "$@"

connect
# shellcheck disable=SC2119 # the script's own arguments are not for terraform
summary=$(make_plan) || { echo "$summary"; exit 1; }
log "$summary"

# A resource whose creation failed is "tainted": replacing it loses nothing.
failed=$(grep -cE '^  # .* is tainted, so (it )?must be replaced' "$LOG_DIR/plan.txt")
case "$summary" in
  "No changes"*) ;;
  *" $failed to destroy."*)
    [ "$failed" = 0 ] || log "creates again what failed last time: $failed"
    confirm "Create dev? It costs about \$0.19 an hour until nightly-down.sh."
    apply_plan
    ;;
  *)
    grep -E '^  # .*(destroyed|replaced)' "$LOG_DIR/plan.txt"
    die "the plan destroys something that works. Review it and apply by hand, or run nightly-down.sh first."
    ;;
esac

url=$(tf output -raw app_url) || die "no app_url output"
log "waiting for $url/api/healthz"
for _ in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$url/api/healthz")
  [ "$code" = 200 ] && break
  sleep "${HEALTH_DELAY:-5}"
done
[ "$code" = 200 ] || die "the API does not answer (last code: $code). dev is running and costs money."

log "ok    dev is up after $(elapsed): $url"
if compgen -G "$ENV_DIR/../../../services/*/Dockerfile" >/dev/null || [ -f "$ENV_DIR/../../../web/package.json" ]; then
  log "It runs stubs. Deploy the real version: gh workflow run deploy.yml --ref main"
fi
log "Run scripts/nightly-down.sh when you are done."
