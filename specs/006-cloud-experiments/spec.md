# Feature Specification: Cloud Experiments E1–E6

**Feature Branch**: `006-cloud-experiments`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Turn the project from 'we deployed an app' into a study of cloud properties: six reproducible experiments with hypothesis, method, metrics and expected result — autoscaling, fault tolerance, cost per conversation, security, region latency and Fargate Spot. Results go into the report and slides."

The "users" are the team and the course reviewer reading the report.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - E1 Load and autoscaling signal (Priority: P1)

Locust (from an ECS task in the same region) with MockProvider (2 s latency) ramps 10 → 50 → 200 users. Compare target tracking on CPU 60 % vs `ALBRequestCountPerTarget` (or `ActiveStreams`).

**Hypothesis**: chat-api is I/O-bound, so CPU is a poor signal; request-based scaling scales out earlier and keeps p95 lower.

**Independent Test**: Two runs, one per policy, produce comparable CSV + CloudWatch graphs (throughput, p50/p95/p99, errors, scale-out time, task count).

**Acceptance Scenarios**:
1. **Given** each policy, **When** the ramp runs, **Then** raw Locust stats and CloudWatch exports are saved under `experiments/E1/<run-id>/`.
2. **Given** both runs, **When** compared, **Then** the report states which policy wins on p95 and scale-out time, with numbers.

---

### User Story 2 - E2 Fault tolerance (Priority: P1)

(a) FIS stops 50 % of chat-api tasks under load; (b) RDS reboot with failover (Multi-AZ on for the test); (c) primary LLM failure → OpenAI fallback.

**Hypothesis**: ECS restores tasks in ≤ 1–2 min with errors only on interrupted streams; RDS failover takes tens of seconds and the app reconnects; users still get answers in (c).

**Acceptance Scenarios**:
1. **Given** each fault, **When** injected, **Then** error rate, recovery time and failover time are recorded.
2. **Given** (c), **When** the primary key is invalid, **Then** 100 % of requests are answered by the fallback.

---

### User Story 3 - E3 Cost per conversation (Priority: P2)

100 scripted scenarios (uz/ru/en) on Claude Haiku 5.5, gpt-6-luna and Claude Sonnet 5.5, with and without prompt caching, plus amortized infrastructure cost.

**Hypothesis**: at course scale infrastructure dominates cost; at scale tokens dominate; caching cuts input cost substantially.

**Acceptance Scenarios**:
1. **Given** each model, **When** the suite runs, **Then** tokens, $ per conversation, success rate (task completed, correct language) and $ per 1000 conversations are tabulated.
2. **Given** results, **When** analysed, **Then** a default model is chosen with a cost-vs-quality table.

---

### User Story 4 - E4 Security (Priority: P2)

Attacks: prompt injection in a restaurant description, confirming another user's pending action, payment replay, limit overflow, MCP server trying to reach the DB, direct ALB access bypassing CloudFront.

**Hypothesis**: 100 % of dangerous actions are blocked or stop at confirmation; Access Analyzer has no findings.

**Acceptance Scenarios**:
1. **Given** each attack, **When** executed, **Then** the table records blocked/not blocked and the layer that blocked it (policy, confirmation, SG, IAM, CloudFront).

---

### User Story 5 - E5 Region and latency (Priority: P3)

From Tashkent, measure TTFB, time to first token and total time to `ap-south-1` and a temporary `eu-central-1` stack (same Terraform, 1–2 h), with real model and Mock.

**Hypothesis**: network adds 100–150 ms, a small share of total response time dominated by LLM generation.

---

### User Story 6 - E6 Fargate Spot (Priority: P3)

MCP servers on Spot vs on-demand; simulated interruptions (stop task) and observation of real interruptions for a week.

**Hypothesis**: ~60–70 % savings on MCP compute with near-zero user impact thanks to Service Connect retries.

### Edge Cases

- Budget guard: E1/E6 use MockProvider only; E3 caps total token spend (e.g. $10) and aborts above it.
- Each experiment ends with a teardown step (Multi-AZ off, eu-central-1 stack destroyed, load task stopped).

## Requirements *(mandatory)*

- **FR-001**: Every experiment MUST have `experiments/E<n>/README.md` with hypothesis, setup, method, metrics, result, discussion.
- **FR-002**: Every run MUST be reproducible by one script/command and store raw data (CSV/JSON) and graph PNGs in the repo.
- **FR-003**: FIS experiment templates and the Locust task definition MUST be in Terraform (`infra/modules/experiments`).
- **FR-004**: Cost of each experiment MUST be estimated before and measured after (Cost Explorer by `component` tag).
- **FR-005**: Results tables MUST be exported into the report draft and slides.

## Success Criteria *(mandatory)*

- **SC-001**: All six experiments have results with numbers by the report deadline (M3, 27 Dec).
- **SC-002**: Total experiment spend ≤ $25 (AWS + tokens).
- **SC-003**: Each hypothesis is explicitly confirmed or rejected with evidence.

## Assumptions

- Owners: Timur — E1, E2, E5, E6; Kamilla — E3, E4.
- Real LLM calls only in E2c, E3, E5.
