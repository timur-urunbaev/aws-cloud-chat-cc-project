#!/usr/bin/env bash
# Destroys the dev environment, including its database and users, then checks
# AWS for anything left that costs money. infra/bootstrap is not touched.
# shellcheck source=scripts/dev_env.sh
. "$(dirname "$0")/dev_env.sh"
parse_args "$@"
stay_awake "$@"

connect
summary=$(make_plan -destroy) || { echo "$summary"; exit 1; }
log "$summary"

case "$summary" in
  "No changes"*) ;;
  "Plan: 0 to add, 0 to change, "*)
    confirm "Destroy dev with its database and users? This cannot be undone."
    apply_plan
    ;;
  *) die "not a plain destroy plan" ;;
esac
drop_failed_cache
log "terraform finished after $(elapsed)"

# Asks each service directly: the tag search lists deleted resources for hours,
# and Terraform knows nothing about what it lost track of.
left=0
check() {
  local what=$1 found
  shift
  if ! found=$(retry "$@" --output text 2>"$LOG_DIR/check"); then
    log "FAIL  $what: could not check, $(tail -1 "$LOG_DIR/check" | cut -c1-150)"
    left=1
    return
  fi
  found=$(echo "$found" | tr '\n\t' '  ' | sed -E 's/(^| )None( |$)/ /g; s/^ +| +$//g')
  if [ -n "$found" ]; then
    log "LEFT  $what: $found"
    left=1
  else
    log "ok    $what"
  fi
}
env_tags=("Name=tag:project,Values=xop" "Name=tag:environment,Values=dev")

check "RDS" aws rds describe-db-instances --query "DBInstances[?starts_with(DBInstanceIdentifier, '$NAME')].DBInstanceIdentifier"
check "RDS snapshots" aws rds describe-db-snapshots --query "DBSnapshots[?starts_with(DBInstanceIdentifier, '$NAME')].DBSnapshotIdentifier"
check "RDS backups" aws rds describe-db-instance-automated-backups --query "DBInstanceAutomatedBackups[?starts_with(DBInstanceIdentifier, '$NAME')].DBInstanceIdentifier"
check "Valkey" aws elasticache describe-serverless-caches --query "ServerlessCaches[?starts_with(ServerlessCacheName, '$NAME')].ServerlessCacheName"
check "ALB" aws elbv2 describe-load-balancers --query "LoadBalancers[?starts_with(LoadBalancerName, '$NAME')].LoadBalancerName"
check "ECS" aws ecs list-clusters --query "clusterArns[?ends_with(@, '/$NAME')]"
check "NAT gateway" aws ec2 describe-nat-gateways --filter "${env_tags[@]}" Name=state,Values=pending,available,deleting --query 'NatGateways[].NatGatewayId'
check "Elastic IP" aws ec2 describe-addresses --filters "${env_tags[@]}" --query 'Addresses[].AllocationId'
check "VPC" aws ec2 describe-vpcs --filters "${env_tags[@]}" --query 'Vpcs[].VpcId'
check "CloudFront" aws cloudfront list-distributions --query "DistributionList.Items[?Comment=='$NAME'].Id"
check "VPC origin" aws cloudfront list-vpc-origins --query "VpcOriginList.Items[?starts_with(Name, '$NAME')].Name"
check "WAF" aws wafv2 list-web-acls --scope CLOUDFRONT --region us-east-1 --query "WebACLs[?starts_with(Name, '$NAME')].Name"
check "Secrets" aws secretsmanager list-secrets --query "SecretList[?starts_with(Name, '$NAME/')].Name"

[ "$left" = 0 ] || die "something is left or could not be checked. Run this script again, then look in the console."
log "ok    dev is gone after $(elapsed), nothing left that costs money by the hour"
