#!/usr/bin/env bash
# Checks an AWS account before the first `terraform apply`. Read-only.
set -uo pipefail

export AWS_REGION="${AWS_REGION:-ap-south-1}" AWS_PAGER=""
failed=0

ok() { echo "ok    $1"; }
warn() { echo "WARN  $1"; }
fail() { echo "FAIL  $1"; failed=1; }

if ! arn=$(aws sts get-caller-identity --query Arn --output text 2>/dev/null); then
  fail "not logged in to AWS: run 'aws login' or 'aws configure sso'"
  exit 1
fi
account=$(echo "$arn" | cut -d: -f5)
case "$arn" in
  *:root) fail "logged in as root: use an admin user" ;;
  *) ok "logged in as ${arn##*/}" ;;
esac

mfa=$(aws iam get-account-summary --query SummaryMap.AccountMFAEnabled --output text 2>/dev/null)
if [ "$mfa" = 1 ]; then ok "root has MFA"; else fail "root MFA is off or could not be checked"; fi

plan=$(aws freetier get-account-plan-state --query accountPlanType --output text 2>/dev/null)
case "$plan" in
  PAID) ok "account is on the Paid plan" ;;
  FREE) fail "account is on the Free plan, which does not allow all services used here" ;;
  *) warn "could not read the account plan: check it in Billing" ;;
esac

budgets=$(aws budgets describe-budgets --account-id "$account" --query 'length(Budgets || `[]`)' --output text 2>/dev/null)
if [ "${budgets:-0}" -gt 0 ] 2>/dev/null; then ok "budgets: $budgets"; else fail "no budget: create one with email alerts first"; fi

# An organization policy (SCP) can block a region even for an administrator.
if error=$(aws ec2 describe-availability-zones --query 'AvailabilityZones[].ZoneName' --output text 2>&1 >/dev/null); then
  ok "region $AWS_REGION is available"
elif echo "$error" | grep -q "service control policy"; then
  fail "region $AWS_REGION is blocked by an organization policy"
else
  fail "cannot use EC2 in region $AWS_REGION"
fi

# chat-api at 10 tasks needs 5 vCPU, registry-api 0.25, and a rolling deploy
# doubles that. The four MCP servers need 1 vCPU, 2 during a deploy.
check_quota() {
  local value
  value=$(aws service-quotas list-service-quotas --service-code fargate \
    --query "Quotas[?contains(QuotaName, '$1')].Value | [0]" --output text 2>/dev/null)
  if [ -z "$value" ] || [ "$value" = None ]; then
    warn "could not read the quota '$1'"
  elif [ "${value%.*}" -ge "$2" ]; then
    ok "$1 quota: ${value%.*}"
  else
    warn "$1 quota is ${value%.*}, full autoscaling needs $2: request an increase"
  fi
}
check_quota "Fargate On-Demand vCPU" 11
check_quota "Fargate Spot vCPU" 2

[ "$failed" = 0 ] && echo "Ready." || echo "Fix the FAIL lines before applying."
exit "$failed"
