# Research: AWS Platform

Decisions are recorded in full as ADR-1…ADR-15 in the work plan
(`plan/CS660-plan-AWS.pdf`, section 3) and will be copied to `docs/adr/`. Summary:

| Decision | Chosen | Rejected alternatives | Why |
|---|---|---|---|
| Compute | ECS on Fargate, Graviton | EKS (~$73/mo control plane), Lambda (SSE, long LLM calls), EC2, App Runner (closed), ECS Express Mode | No control-plane fee, IAM per task, FIS/Service Connect integration |
| Region | ap-south-1, 2 AZ (2026-12-28) | us-east-1 (cheaper, closer to the LLM APIs, but closed by an organization policy), eu-central-1 | Open in the account, closer to Tashkent; verified by E5 |
| Network | private subnets + 1 NAT | public IPs per task, interface endpoints, NAT per AZ | Cheapest secure option; single NAT is a documented trade-off |
| Edge | CloudFront + S3 OAC + VPC origin → internal ALB, SSE | API Gateway HTTP API, public ALB, WebSocket | Only CloudFront public; same-origin; fallback to public ALB with prefix list |
| Service-to-service | Service Connect | ALB per service, Cloud Map DNS, App Mesh (deprecated) | Retries, outlier detection, per-service metrics |
| DB | RDS PostgreSQL db.t4g.micro | Aurora Serverless v2, DynamoDB, Postgres in container | Managed, cheap, SQL for analytics |
| Cache | ElastiCache Serverless Valkey | cache.t4g.micro node, Redis OSS | Cheaper than smallest node, multi-AZ |
| Auth | Cognito Essentials | own auth, Cognito Lite | Secure, free to 10,000 MAU; Lite has no Managed Login |
| IaC | Terraform ≥ 1.10, S3 native lock | CDK, CloudFormation | Explicit, demoable plan, fast destroy/apply |
| CI/CD | GitHub Actions + OIDC | CodePipeline | Free, no long-lived keys |
| Cost | Graviton, Spot for MCP, nightly destroy | — | ~20 % and up to 70 % savings |

Open items to verify before apply: current Fargate/NAT/Valkey prices, CloudFront VPC
origin AZ support, SSE behaviour through VPC origin (R3).

Resolved: R1, personal AWS account (2026-12-27), so per-service IAM roles and GitHub OIDC stay as designed.
