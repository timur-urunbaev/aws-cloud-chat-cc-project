---
description: "Tasks for 005-aws-platform"
---

# Tasks: AWS Platform

**Owner**: Timur; Kamilla reviews.

## Phase 1: Setup (account & bootstrap)

- [ ] T001 Account hygiene: root MFA, IAM Identity Center / admin user with MFA, billing alerts, confirm Paid plan + credits
- [X] T002 `infra/bootstrap`: S3 state bucket (versioning, SSE-KMS), GitHub OIDC provider
- [X] T003 [P] `infra/envs/dev` skeleton with backend `use_lockfile = true`, default tags (`project=xop`, `component=*`)
- [X] T004 [P] tflint + `terraform fmt -check` + validate in `terraform.yml`

## Phase 2: Foundational modules

- [X] T005 `modules/network`: VPC, 2 AZ (exclude use1-az3), NAT ×1, S3 gateway endpoint, SG chain
- [X] T006 `modules/ecs-cluster`: cluster, Container Insights, Service Connect namespace, FARGATE/FARGATE_SPOT providers
- [X] T007 `modules/ecs-service`: task def (ARM64), task/execution roles, `secrets.valueFrom`, Service Connect, health check, circuit breaker, autoscaling inputs
- [X] T008 ECR repositories in `infra/bootstrap` (survive nightly destroy; scan on push, lifecycle keep 10)

## Phase 3: User Story 1 - One-command environment (P1) 🎯

- [X] T009 [US1] `modules/data`: RDS PG16 t4g.micro (KMS, managed password, `multi_az` var), ElastiCache Serverless Valkey (TLS)
- [X] T010 [US1] `modules/auth`: Cognito pool (Essentials), PKCE client, Managed Login, `admins` group
- [X] T011 [US1] `modules/edge`: internal ALB (idle 300 s), S3 + OAC, CloudFront with `/api/*` → VPC origin, WAF rate rule; `edge_mode` fallback
- [X] T012 [US1] Secrets Manager entries for LLM keys and MCP tokens (values set out-of-band)
- [X] T013 [US1] Wire 6 services via `ecs-service` in `envs/dev/main.tf`
- [ ] T014 [US1] `scripts/smoke.sh` (healthz, login token, one chat message with Mock)
- [ ] T015 [US1] Measure apply/destroy time; verify no leftovers via tag search
  - 2026-12-29, partial: the destroy leaves nothing billable. The tag search lists deleted ECS objects for a while, so check each service directly. Slowest steps: RDS create 8m52s, VPC origin create 9m19s and delete 7m12s; the second half of the destroy (73 resources) took 12m39s.
  - Still to measure: one uninterrupted apply (goal: 20 min or less) and destroy. The first apply was split by the RDS error, the destroy by the laptop sleeping.

## Phase 4: User Story 2 - CI/CD (P1)

- [X] T016 [US2] `modules/ci-oidc`: `gha-plan` (read-only, PR) and `gha-deploy` (main only), called from `infra/bootstrap`
- [ ] T017 [US2] `ci.yml`: ruff/mypy/pytest per service, web lint/test, gitleaks, Trivy
- [X] T018 [US2] `terraform.yml`: plan on PR posted as comment (`-lock=false`, the role cannot write; the repo is public, so mask the account id)
- [ ] T019 [US2] `deploy.yml` (start from the newest task definition revision, which is where Terraform puts env changes; drop the stub `command`; deploy MCP → registry-api → chat-api because of Service Connect): buildx arm64 matrix → ECR → migration one-off task → update services → wait stable; web build → S3 sync → invalidation
- [ ] T020 [US2] Rollback test with a failing health check image

## Phase 5: User Story 3 - Observability & cost (P2)

- [ ] T021 [US3] `modules/observability`: log groups 14 d, dashboard (ALB, ECS, EMF `Xop` metrics), alarms (5xx, p95, CostUSD/h) → SNS email
- [ ] T022 [US3] CloudTrail, Budgets 50/80/100 % of $100, activate `component` cost allocation tag
  - Done 2026-12-29: CloudTrail and the budget, in `infra/bootstrap`. The budget is yearly because the $100 is for the whole course.
  - Open, manual: activate the tags in the organization's management account (`docs/runbook.md`); a member account is not allowed to.
- [ ] T023 [US3] `scripts/nightly-down.sh` / `morning-up.sh` (destroy/apply or scale-to-zero + RDS stop)
  - Written 2027-01-01 as destroy/apply. Scale-to-zero would still pay for NAT, ALB and Valkey. Still to do: one full run on AWS, which also completes T015.

## Phase 6: User Story 4 - Elastic runtime (P2)

- [ ] T024 [US4] chat-api target tracking: `ALBRequestCountPerTarget` (and CPU 60 % variant via variable for E1)
- [ ] T025 [US4] Spot strategy for MCP services: variable `mcp_capacity` (`spot`/`on_demand`), switch must force a new deployment, not replace the service; Service Connect retry/timeout config
- [ ] T026 [US4] IAM Access Analyzer check; least-privilege review per role

## Phase 7: Polish

- [ ] T027 [P] `docs/runbook.md` (incl. switching `mcp_capacity` to `on_demand` before the defense; bootstrap → apply → demo → destroy, ≤ 20 min from zero)
- [ ] T028 [P] Copy ADR-1…15 from the work plan to `docs/adr/`
- [ ] T029 [P] Architecture diagram export for report/slides

## Dependencies

- T005–T008 block all US. App images from 001/002 needed for T013 (use hello-world images until ready).
