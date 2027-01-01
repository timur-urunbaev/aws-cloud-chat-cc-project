# Feature Specification: AWS Platform (IaC, CI/CD, observability, cost)

**Feature Branch**: `005-aws-platform`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Deploy Xop entirely on AWS with Terraform: VPC in two AZs, CloudFront + S3 for the SPA, CloudFront VPC origin to an internal ALB, ECS Fargate (Graviton) with Service Connect, Fargate Spot for MCP servers, RDS PostgreSQL, ElastiCache Serverless Valkey, Cognito, Secrets Manager + KMS, CloudWatch dashboards/alarms, Budgets, FIS. CI/CD with GitHub Actions via OIDC. Environment can be destroyed nightly and recreated in under 20 minutes."

The "users" of this feature are the two developers (operators) and the course reviewer.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One-command environment (Priority: P1)

An operator runs `terraform apply` in `infra/envs/dev` and gets a working Xop at
`https://<id>.cloudfront.net`; `terraform destroy` removes everything billable.

**Why this priority**: Everything else runs on it; nightly destroy is the main cost lever.

**Independent Test**: From an empty account (after bootstrap), apply → smoke test passes → destroy → Cost Explorer/Tag Editor show no remaining tagged resources except those of `infra/bootstrap` (state bucket, OIDC provider, CI roles, ECR, LLM key secrets, budget, CloudTrail).

**Acceptance Scenarios**:

1. **Given** bootstrap done (state bucket, OIDC provider), **When** `terraform apply` runs, **Then** it completes in ≤ 20 min and `/api/healthz` returns 200 via CloudFront.
2. **Given** the environment, **When** someone tries to reach the ALB directly from the internet, **Then** it is unreachable (internal ALB, SG allows only the CloudFront VPC origin).
3. **Given** `terraform destroy`, **When** it completes, **Then** NAT Gateway, ALB, ECS, RDS, Valkey, CloudFront are gone.

---

### User Story 2 - Automatic deploys from GitHub (Priority: P1)

On PR: lint, tests, `terraform plan` posted as a comment. On merge to `main`: ARM64
images built, pushed to ECR (scan on push), migrations run as a one-off ECS task,
services rolled with deployment circuit breaker; SPA synced to S3 and CloudFront invalidated.

**Independent Test**: Merge a visible text change; within 10 min it is live; a deliberately broken image is rolled back automatically.

**Acceptance Scenarios**:

1. **Given** GitHub Actions, **When** it authenticates to AWS, **Then** it uses OIDC with a role restricted to this repo and `main` (plan role for PRs is read-only).
2. **Given** new tasks fail health checks, **When** deploying, **Then** the circuit breaker rolls back and the workflow fails.

---

### User Story 3 - Observability and cost control (Priority: P2)

A CloudWatch dashboard shows requests, p50/p95 latency, 5xx, active streams, task
count, LLM tokens and cost per provider, tool latency/errors. Alarms fire on 5xx rate,
p95 latency, hourly LLM cost. Budgets alert at 50/80/100 % of $100.

**Independent Test**: Run a 5-minute load with MockProvider; all widgets show data; force 5xx → alarm → email/SNS.

---

### User Story 4 - Elastic and resilient runtime (Priority: P2)

chat-api autoscales 2–10 tasks on a request-based metric (and CPU for comparison in E1);
MCP servers run on Fargate Spot with Service Connect retries; RDS Multi-AZ can be
toggled by a variable for E2.

**Independent Test**: Stop half the chat-api tasks under load; ECS restores desired count ≤ 2 min; error rate limited to interrupted streams.

### Edge Cases

- CloudFront VPC origin unavailable or SSE buffered: fallback to public ALB restricted by the CloudFront origin-facing prefix list + secret header (variable `edge_mode = "public_alb"`).
- Spot capacity unavailable: ECS does not fall back to FARGATE; it retries until Spot returns, and the affected MCP services stay down meanwhile. Accepted risk (2026-12-28). Mitigation: variable `mcp_capacity = "on_demand"`, set before the defense.
- If the region is ever `us-east-1`: avoid AZ `use1-az3` (not supported by CloudFront VPC origins).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Terraform ≥ 1.10, AWS provider, S3 backend with `use_lockfile = true`; modules `network`, `data`, `ecs-cluster`, `ecs-service` (reused for 6 services), `edge`, `auth`, `observability`, `ci-oidc`, `experiments`.
- **FR-002**: VPC 10.0.0.0/16, 2 AZs, public subnets (NAT ×1, IGW), private subnets for ALB, tasks, RDS, Valkey; S3 gateway endpoint.
- **FR-003**: Security groups chained: CloudFront VPC origin → ALB → chat-api/registry-api → MCP servers; DB/Valkey only from app SGs.
- **FR-004**: CloudFront: default behaviour S3 (OAC) for SPA; `/api/*` to VPC origin, caching disabled, all headers/cookies forwarded as needed, origin response timeout 60 s, keep-alive tuned; WAF rate-based rule.
- **FR-005**: ALB idle timeout 300 s; target health check `/healthz`.
- **FR-006**: ECS cluster with Container Insights, Service Connect namespace; each service has own task role and execution role; secrets via `valueFrom`.
- **FR-007**: Capacity providers: chat-api base 1 on FARGATE; MCP servers on FARGATE_SPOT only, switchable to FARGATE with the variable `mcp_capacity` (`spot` by default, `on_demand` for the defense).
- **FR-008**: RDS PostgreSQL 16 db.t4g.micro, gp3 20 GB, KMS, generated write-only password in Secrets Manager (`manage_master_user_password` fails in this account), backups 1 day, `multi_az` variable.
- **FR-009**: ElastiCache Serverless Valkey with TLS and maximum limits (1 GB, 5000 ECPU/s) as a cost cap; no minimum limits, which are billed when idle.
- **FR-010**: Cognito User Pool (Essentials: Managed Login is not available in Lite), app client with PKCE, Managed Login, `admins` group.
- **FR-011**: Observability: log groups (14-day retention), EMF namespace `Xop`, dashboard, alarms → SNS email, CloudTrail, Budgets 50/80/100 %, cost allocation tag `component`.
- **FR-012**: GitHub Actions workflows `ci.yml`, `deploy.yml`, `terraform.yml`; OIDC roles `gha-plan` (read-only) and `gha-deploy` (ECR push, ECS update, S3 sync, CloudFront invalidation, run migration task).
- **FR-013**: gitleaks and Trivy in CI; ECR scan on push; images run as non-root.
- **FR-014**: Runbook `docs/runbook.md`: bootstrap, apply, destroy, rotate keys, nightly shutdown, recover.

## Success Criteria *(mandatory)*

- **SC-001**: Apply from zero ≤ 20 min; destroy leaves 0 billable resources in `envs/dev` (checked by tag search). Only `infra/bootstrap` stays: the state bucket, ECR images and two LLM key secrets (about $1/month plus storage).
- **SC-002**: Merge-to-live ≤ 10 min; failed deploy auto-rollback in 100 % of test cases.
- **SC-003**: Total AWS spend for the project ≤ $100 (target $75–85), tracked weekly.
- **SC-004**: IAM Access Analyzer reports no unintended external access; no secrets in repo (gitleaks clean).

## Assumptions

- Region `ap-south-1`; personal AWS account (R1 resolved 2026-12-27; Learner Lab is out of scope, no `use_lab_role` path). Paid plan and credits still to be confirmed in T001.
- Default `*.cloudfront.net` domain, no custom domain/ACM.
- Single environment `dev` used for demo and experiments.
