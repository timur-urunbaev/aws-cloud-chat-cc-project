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
- [X] T014 [US1] `scripts/smoke.sh` (healthz, login token, one chat message with Mock)
  - 2027-01-01: the checks without a token passed in AWS, all of them passed locally with Mock. The web client allows only the login page, so the token comes from a browser login: `XOP_TOKEN`.
- [X] T015 [US1] Measure apply/destroy time; verify no leftovers via tag search
  - 2027-01-01, from zero with `scripts/morning-up.sh`: API answers after 15m58s (goal: 20 min or less). `scripts/nightly-down.sh`: 24m30s, nothing billable left.
  - Slowest steps: VPC origin and RDS, about 9 min each, in parallel; then CloudFront.
  - The tag search lists deleted resources for hours, so the script asks each service directly.

## Phase 4: User Story 2 - CI/CD (P1)

- [X] T016 [US2] `modules/ci-oidc`: `gha-plan` (read-only, PR) and `gha-deploy` (main only), called from `infra/bootstrap`
- [ ] T017 [US2] `ci.yml`: ruff/mypy/pytest per service, web lint/test, gitleaks, Trivy
  - 2027-01-01: lint, types, tests and image build for `chat-api`. Still to do: gitleaks, Trivy, web.
- [X] T018 [US2] `terraform.yml`: plan on PR posted as comment (`-lock=false`, the role cannot write; the repo is public, so mask the account id)
- [X] T019 [US2] `deploy.yml` (start from the newest task definition revision, which is where Terraform puts env changes; drop the stub `command`; deploy MCP → registry-api → chat-api because of Service Connect): buildx arm64 matrix → ECR → migration one-off task → update services → wait stable; web build → S3 sync → invalidation
  - Written 2027-01-01: `deploy.yml` and `scripts/deploy.py`, tested against a fake AWS.
  - Checked 2027-01-01 in a running `dev`: migration 49 s, rollout of `chat-api` 6m25s, of which about 5 min is ECS closing the deployment after the new tasks already serve. `terraform plan` shows no drift afterwards. The web part has not run yet: there is no `web/`.
- [X] T020 [US2] Rollback test with a failing health check image
  - 2027-01-01: the real image with a command that never listens. ECS went back to the old revision by itself after 250 s, closed the rollback after 500 s; 191 requests during that time, none failed. Done with `update-service`, so the failure message of `deploy.py` is covered only by its tests.

## Phase 5: User Story 3 - Observability & cost (P2)

- [X] T021 [US3] `modules/observability`: log groups 14 d, dashboard (ALB, ECS, EMF `Xop` metrics), alarms (5xx, p95, CostUSD/h) → SNS email
  - Written 2027-01-01. The topic is in `infra/bootstrap`, so its email is confirmed once. Charts and the 5xx formula checked on metrics of a real run.
  - Checked 2027-01-01: `chat-api` scaled to 0, 60 requests got 503, the alarm fired about 3 min later and SNS delivered the email.
- [ ] T022 [US3] CloudTrail, Budgets 50/80/100 % of $100, activate `component` cost allocation tag
  - Done 2026-12-29: CloudTrail and the budget, in `infra/bootstrap`. The budget is yearly because the $100 is for the whole course.
  - Open, manual: activate the tags in the organization's management account (`docs/runbook.md`); a member account is not allowed to.
- [X] T023 [US3] `scripts/nightly-down.sh` / `morning-up.sh` (destroy/apply; scale-to-zero would still pay for NAT, ALB and Valkey)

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
