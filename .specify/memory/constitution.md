<!--
Sync Impact Report
- Version change: (template) → 1.0.0
- Added principles: I–VIII (all new)
- Added sections: Technology & Platform Constraints, Development Workflow & Quality Gates, Governance
- Templates requiring updates: none (stock Spec Kit templates are used as-is)
- Resolved 2026-12-27: AWS account type is personal (not Learner Lab)
- Deferred TODOs: defense date unconfirmed
-->

# Xop Constitution

Xop is a localized AI chat platform for Uzbekistan that lets a user talk to an
external LLM in Uzbek, Russian or English and have it act on local services
(Yandex Eda, Yandex Lavka, Yandex Dostavka, Yandex Go, Uzum Market, Uzum Tezkor,
Uzum Bank, Ucell) through MCP integrations. It is the CS660 Cloud Computing final
project (New Uzbekistan University, Fall 2026). Its primary purpose is to
demonstrate how cloud infrastructure delivers scalability, fault tolerance,
security and cost control for such a service.

## Core Principles

### I. Model-as-a-Service Only (NON-NEGOTIABLE)
The platform MUST NOT host, fine-tune or train any LLM. Models are consumed over
HTTPS from external providers (Anthropic primary, OpenAI fallback) behind a single
`LLMProvider` interface. A `MockProvider` with configurable latency MUST exist so
load and resilience tests spend no tokens. No GPU, SageMaker, vLLM or Bedrock
self-hosting appears in any spec, plan or task.

### II. AWS-Native, Managed-First
Every runtime component runs on AWS in `us-east-1` (region is a Terraform
variable). Prefer managed services over self-operated ones: ECS on Fargate
(Graviton/ARM64), CloudFront + S3, internal ALB as a CloudFront VPC origin,
RDS for PostgreSQL, ElastiCache Serverless (Valkey), Cognito, Secrets Manager,
KMS, CloudWatch, FIS, Budgets. Kubernetes/EKS, self-managed EC2 fleets and
databases in containers are out of scope unless a spec justifies them in
Complexity Tracking.

### III. Infrastructure as Code, Reproducible in Minutes
All AWS resources MUST be created by Terraform (≥ 1.10, S3 state with native
lockfile). Console-only changes are forbidden except for one-time account
bootstrap (root MFA, billing). `terraform apply` from zero to a working demo
MUST take ≤ 20 minutes and `terraform destroy` MUST leave no billable resources,
so the environment can be torn down nightly.

### IV. Safety Outside the Model (NON-NEGOTIABLE)
The LLM never decides whether a side effect is allowed. Every MCP tool has a
policy stored in the registry (`read`, `write`, `payment`, amount limits) and every
service has user-level permissions. `write` and `payment` calls execute only after
an explicit user confirmation bound to the same user and the same argument hash,
with an idempotency key. Confirmation cards render validated arguments, never model
text. Tool outputs are passed to the model as tagged data, never as instructions.

### V. Least Privilege and Zero Standing Secrets
Each ECS service has its own task role and execution role, reading only its own
secrets. Secrets live in Secrets Manager and enter containers via `valueFrom`;
they never appear in code, images, logs or plaintext Terraform state. CI/CD uses
GitHub Actions OIDC, no long-lived AWS keys. Only CloudFront is public; ALB, tasks,
RDS and Valkey stay in private subnets with chained security groups. TLS in transit,
KMS at rest.

### VI. Observable and Cost-Aware by Default
Every request carries `request_id` and `conversation_id` through structured JSON
logs. LLM latency, tokens in/out/cached, USD cost per provider/model, tool latency
and errors, and active streams are emitted as CloudWatch EMF metrics. Every AWS
resource carries a `component` cost tag. Budgets alert at 50/80/100 %. A feature
without metrics for its key path is not done.

### VII. Stateless Services, Horizontal Scale
`chat-api`, `registry-api` and MCP servers hold no in-process state between
requests; conversation state lives in PostgreSQL, ephemeral state (sessions,
rate limits, pending confirmations, tool-schema cache) in Valkey. MCP servers use
the stateless Streamable HTTP transport so they scale without sticky sessions and
tolerate Fargate Spot interruption.

### VIII. Measured Claims (Experiments over Assertions)
Architectural claims (autoscaling signal, failover time, region latency, Spot
savings, cost per conversation, attack blocking) MUST be backed by a reproducible
experiment (E1–E6) with hypothesis, method, metrics and raw results committed to
the repository. Test-first applies to contracts and security rules: contract and
security tests are written before the implementation they guard.

## Technology & Platform Constraints

- Backend: Python 3.12, FastAPI (async), Pydantic v2, SQLAlchemy 2 + Alembic,
  redis-py (Valkey, TLS), official MCP Python SDK (FastMCP), httpx.
- Frontend: React + Vite + TypeScript SPA, served from S3 via CloudFront; dark
  theme per the Xop mockups.
- Streaming: Server-Sent Events with a heartbeat every 15 s; ALB idle timeout 300 s.
- Containers: ARM64 images on `python:3.12-slim` (or distroless), non-root,
  ECR scan on push.
- Languages: UI and model replies support `uz`, `ru`, `en`; user language is a
  profile setting with auto-detect fallback.
- Real third-party integrations and real payments are out of scope: all service
  backends are interface-compatible mock MCP servers with Tashkent fixtures.
- Budget: total AWS spend for the course ≤ $100 (target $75–85).

## Development Workflow & Quality Gates

- Monorepo layout: `services/`, `web/`, `infra/`, `loadtest/`, `docs/`,
  `.github/workflows/`, `specs/`.
- Spec-Driven Development with Spec Kit: `/speckit-specify` → `/speckit-clarify`
  → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement`
  → `/speckit-converge`. Every PR references a spec folder and task IDs.
- All changes go through a PR reviewed by the other team member.
- PR gates: ruff + mypy, pytest (unit + contract), web lint/typecheck/tests,
  `terraform fmt`/`validate`/`plan` posted as a comment, gitleaks, Trivy/ECR scan.
- Deploy on merge to `main`: build ARM64 images, push to ECR, rolling ECS deploy
  with deployment circuit breaker and automatic rollback.
- Interfaces (OpenAPI, SSE event format, DB schema, env vars) are frozen in the
  contracts folders; changing them requires updating the contract first.

## Governance

This constitution supersedes other practices for the Xop repository. Every
`/speckit-plan` MUST run the Constitution Check against principles I–VIII and
record any justified violation in Complexity Tracking. Amendments are made with
`/speckit-constitution`, agreed by both team members, and versioned with SemVer
(MAJOR: principle removed or redefined; MINOR: principle or section added;
PATCH: wording). Owners: Timur Urunbaev (platform, infrastructure, experiments
E1/E2/E5/E6, cost), Kamilla Juraeva (application, UI, security flow, E3/E4).

**Version**: 1.0.0 | **Ratified**: 2026-12-19 | **Last Amended**: 2026-12-19
