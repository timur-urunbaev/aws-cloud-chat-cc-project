# Implementation Plan: AWS Platform

**Branch**: `005-aws-platform` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

Terraform modules provision network, data, edge, auth, ECS and observability in
`ap-south-1` (Mumbai). A reusable `ecs-service` module defines task definition, roles, Service
Connect, autoscaling and capacity strategy for each of the six services. GitHub
Actions deploys via OIDC. See [research.md](./research.md) for decisions.

## Technical Context

**Language/Version**: HCL (Terraform ≥ 1.10), Bash, YAML (GitHub Actions)

**Primary Dependencies**: hashicorp/aws provider (current major), docker buildx (arm64), aws-actions/configure-aws-credentials, tflint, checkov (optional)

**Storage**: S3 state bucket (versioned, encrypted, lockfile)

**Testing**: `terraform validate`, tflint, `terraform plan` in PR; post-apply smoke test script `scripts/smoke.sh`; FIS templates validated in 006

**Target Platform**: AWS ap-south-1; the CloudFront WAF lives in us-east-1, as AWS requires

**Project Type**: infrastructure

**Performance Goals**: apply ≤ 20 min; deploy ≤ 10 min

**Constraints**: budget ≤ $100; no long-lived keys; only CloudFront public

**Scale/Scope**: 1 env, 6 ECS services, 2–10 chat-api tasks

## Task sizing (initial)

| Service | CPU / Mem | Desired | Capacity |
|---|---|---|---|
| chat-api | 0.5 vCPU / 1 GB | 2 (2–10) | FARGATE base 1 + SPOT weight 0 (on-demand) |
| registry-api | 0.25 / 0.5 GB | 1 | FARGATE |
| mcp-taxi, mcp-food, mcp-billing | 0.25 / 0.5 GB | 1 each | FARGATE_SPOT (`mcp_capacity` switches to FARGATE) |
| mcp-commerce | 0.25 / 0.5 GB | 1 | FARGATE_SPOT (same switch) |

## Constitution Check

| Principle | Status | Note |
|---|---|---|
| II. AWS-native | PASS | All managed |
| III. IaC | PASS | Everything in Terraform; bootstrap documented |
| V. Least privilege | PASS | Per-service roles, OIDC scoped to repo/branch, Access Analyzer |
| VI. Observability & cost | PASS | Dashboard, alarms, Budgets, tags |

## Project Structure

```text
infra/
├── bootstrap/            # state bucket, GitHub OIDC provider and roles, ECR, LLM key secrets (applied once, local state)
├── modules/
│   ├── network/          # VPC, subnets, NAT, IGW, S3 endpoint, SGs
│   ├── data/             # RDS, ElastiCache Serverless, KMS
│   ├── auth/             # Cognito pool, client, admins group, Managed Login
│   ├── edge/             # S3 SPA bucket, CloudFront, OAC, VPC origin, WAF, internal ALB
│   ├── ecs-cluster/      # cluster, Container Insights, Service Connect namespace, capacity providers
│   ├── ecs-service/      # task def, roles, secrets, SC config, autoscaling, circuit breaker
│   ├── observability/    # log groups, dashboard, alarms, SNS, CloudTrail, Budgets
│   ├── ci-oidc/          # gha-plan, gha-deploy roles
│   └── experiments/      # FIS templates, loadtest task def (used by 006)
└── envs/dev/{main.tf, variables.tf, terraform.tfvars, outputs.tf}
.github/workflows/{ci.yml, deploy.yml, terraform.yml}
scripts/{smoke.sh, nightly-down.sh, morning-up.sh}
docs/{runbook.md, adr/}
```

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| ECR images, LLM key secrets and the state bucket stay after `terraform destroy` (principle III) | The morning apply needs images and keys to start services; state must outlive the environment | Rebuilding and pushing 6 images on every apply threatens the 20 min limit |
| HTTP between CloudFront and the ALB (principle V, TLS in transit) | No custom domain, so no certificate for the ALB; in the default mode traffic stays on the AWS private network | A domain plus ACM certificate would fix it; not in budget or scope yet |
| `origin_secret` in Terraform state, only with `edge_mode = "public_alb"` (principle V) | CloudFront has no write-only custom headers | Prefix list alone lets any CloudFront distribution reach the ALB |
| Region `ap-south-1` instead of `us-east-1` (principle II) | An organization policy closes every other region we checked; Mumbai is also closer to Tashkent | Opening `us-east-1` needs a policy change. Cost: NAT +24 %, RDS +31 %, ALB +6 %; longer path to the LLM APIs |
| CloudFront VPC origin (newer feature) | Keeps ALB fully private | Public ALB kept as `edge_mode` fallback |
