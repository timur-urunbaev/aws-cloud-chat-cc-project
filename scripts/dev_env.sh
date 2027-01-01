# shellcheck shell=bash
# Shared by morning-up.sh and nightly-down.sh. Sourced, not run.
set -uo pipefail

export AWS_REGION="${AWS_REGION:-ap-south-1}" AWS_PAGER=""
export NAME=xop-dev
ENV_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../infra/envs/dev" && pwd)"
STARTED=$(date +%s)

log() { echo "$(date +%H:%M:%S) $*"; }
die() { log "FAIL  $*"; exit 1; }
elapsed() { local s=$(($(date +%s) - STARTED)); echo "$((s / 60))m$((s % 60))s"; }

# A Mac that falls asleep breaks a running apply or destroy. Does not help when
# the lid is closed.
stay_awake() {
  if [ -z "${XOP_AWAKE:-}" ] && command -v caffeinate >/dev/null; then
    XOP_AWAKE=1 exec caffeinate -is "$0" "$@"
  fi
  if command -v pmset >/dev/null && [[ $(pmset -g batt) == *"Battery Power"* ]]; then
    log "WARN  running on battery: plug the Mac in and keep the lid open"
  fi
}

# Hotspots and home routers drop DNS answers now and then.
retry() {
  local i
  for i in 1 2 3; do
    "$@" && return 0
    [ "$i" = 3 ] || sleep "${RETRY_DELAY:-5}"
  done
  return 1
}

confirm() {
  [ "$ASSUME_YES" = 1 ] && return 0
  local answer
  read -r -p "$1 Type 'yes': " answer
  [ "$answer" = yes ] || die "cancelled, nothing was changed"
}

parse_args() {
  ASSUME_YES=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --yes) ASSUME_YES=1 ;;
      *) echo "usage: $(basename "$0") [--yes]   --yes: do not ask" >&2; exit 2 ;;
    esac
    shift
  done
}

tf() { terraform -chdir="$ENV_DIR" "$@"; }

# Runs on every exit, also after Ctrl+C: background jobs ignore Ctrl+C.
cleanup() {
  # shellcheck disable=SC2046 # one pid per word
  kill $(jobs -p) 2>/dev/null
  rm -f "$LOG_DIR/plan" # may contain sensitive values
}

connect() {
  local account
  LOG_DIR="$(mktemp -d)"
  trap cleanup EXIT
  account=$(retry aws sts get-caller-identity --query Account --output text 2>"$LOG_DIR/login") \
    || die "not logged in to AWS, or no network: $(tail -1 "$LOG_DIR/login")"
  tf init -input=false -reconfigure -lockfile=readonly \
    -backend-config="bucket=xop-tfstate-$account" >"$LOG_DIR/init" 2>&1 \
    || die "terraform init: $(grep -A3 'Error' "$LOG_DIR/init")"
}

# make_plan <terraform plan options>: saves the plan and prints its last line.
make_plan() {
  tf plan -input=false -no-color -lock-timeout=60s -out="$LOG_DIR/plan" "$@" >"$LOG_DIR/plan.txt" 2>&1 \
    || { grep -A12 'Error' "$LOG_DIR/plan.txt"; die "terraform plan"; }
  grep -E '^(Plan:|No changes)' "$LOG_DIR/plan.txt" || echo "No changes except outputs"
}

# Terraform retries some rejected requests without a word, for up to an hour.
# CloudTrail shows them a few minutes later. Two kinds are normal and skipped:
# the provider removes default egress rules twice, CloudFront tries IPv6 first.
report_rejected() {
  local since=$1 seen="$LOG_DIR/seen"
  : >"$seen"
  while sleep "${WATCH_INTERVAL:-90}" >/dev/null 2>&1; do
    aws cloudtrail lookup-events --start-time "$since" --max-results 50 \
      --lookup-attributes AttributeKey=ReadOnly,AttributeValue=false \
      --query 'Events[].CloudTrailEvent' --output json 2>/dev/null \
      | jq -r '.[] | fromjson | select(.errorCode) | "\(.eventName): \(.errorCode) \(.errorMessage // "")"' 2>/dev/null \
      | sort -u | while IFS= read -r line; do
        grep -qxF -- "$line" "$seen" && continue
        echo "$line" >>"$seen"
        [[ $line == RevokeSecurityGroupEgress:*NotFound* || $line == AssignIpv6Addresses:* ]] && continue
        log "WARN  AWS rejected a request: $line"
      done
  done
}

# A cache whose creation failed stays in AWS, but Terraform forgets it: the name is
# taken and destroy leaves it behind. It never worked, so it holds no data.
drop_failed_cache() {
  local query="ServerlessCaches[?ServerlessCacheName=='$NAME'].Status"
  [ "$(aws elasticache describe-serverless-caches --query "$query" --output text 2>/dev/null)" = create-failed ] || return 0
  log "removing the Valkey cache whose creation failed"
  aws elasticache delete-serverless-cache --serverless-cache-name "$NAME" >/dev/null || die "could not delete the failed cache"
  for _ in $(seq 1 40); do
    [ -z "$(aws elasticache describe-serverless-caches --query "$query" --output text)" ] && return 0
    sleep "${HEALTH_DELAY:-5}"
  done
  die "the failed cache is still being deleted, try again in a few minutes"
}

# Applies the saved plan. Prints progress once a minute.
apply_plan() {
  drop_failed_cache
  local out="$LOG_DIR/apply.txt" watcher progress code
  : >"$out"
  report_rejected "$(date -u +%Y-%m-%dT%H:%M:%SZ)" &
  watcher=$!
  while sleep "${PROGRESS_INTERVAL:-60}" >/dev/null 2>&1; do
    log "$(grep -cE '(Creation|Destruction|Modifications) complete' "$out") done; $(tail -1 "$out" | cut -c1-120)"
  done &
  progress=$!
  tf apply -input=false -no-color "$LOG_DIR/plan" >"$out" 2>&1
  code=$?
  kill "$watcher" "$progress" 2>/dev/null
  wait "$watcher" "$progress" 2>/dev/null
  if [ "$code" != 0 ]; then
    grep -A8 'Error' "$out" | head -40
    log "full log: $out"
    die "terraform stopped after $(elapsed). What was created keeps costing money: run this script again, or nightly-down.sh."
  fi
  grep -E '^Apply complete' "$out"
}
