---
description: "Tasks for 006-cloud-experiments"
---

# Tasks: Cloud Experiments

## Phase 1: Setup

- [ ] T001 [P] `loadtest/locustfile.py` with SSE reading and token pool (Cognito test users)
- [ ] T002 [P] `experiments/collect.py` + `plot.py`
- [ ] T003 `infra/modules/experiments`: Locust ECS task def, FIS role and templates
- [ ] T004 Experiment README template (hypothesis, method, metrics, result, discussion)

## Phase 2: E1 Autoscaling (P1) — Timur

- [ ] T005 [US1] Run ramp with CPU 60 % policy; save run
- [ ] T006 [US1] Run ramp with ALBRequestCountPerTarget policy; save run
- [ ] T007 [US1] Compare and write `experiments/E1/README.md`

## Phase 3: E2 Fault tolerance (P1) — Timur

- [ ] T008 [US2] FIS stop 50 % chat-api tasks under load
- [ ] T009 [US2] Enable Multi-AZ, FIS RDS reboot with failover, disable Multi-AZ
- [ ] T010 [US2] Primary LLM failure → fallback measurement
- [ ] T011 [US2] Write `experiments/E2/README.md`

## Phase 4: E3 Cost per conversation (P2) — Kamilla

- [ ] T012 [P] [US3] 100 scenarios uz/ru/en with success criteria in `loadtest/scenarios/e3/`
- [ ] T013 [US3] Runner with model switch and spend cap; with/without caching
- [ ] T014 [US3] Cost-vs-quality table + infra amortization; `experiments/E3/README.md`

## Phase 5: E4 Security (P2) — Kamilla

- [ ] T015 [US4] Run `tests/security` suite (003 T013) in AWS + SG/IAM/CloudFront bypass checks
- [ ] T016 [US4] IAM Access Analyzer report; `experiments/E4/README.md`

## Phase 6: E5 Region (P3) — Timur

- [ ] T017 [US5] Apply temporary eu-central-1 stack (region variable), measure from Tashkent, destroy
- [ ] T018 [US5] `experiments/E5/README.md`

## Phase 7: E6 Spot (P3) — Timur

- [ ] T019 [US6] Spot vs on-demand cost from Cost Explorer; simulated interruptions under load
- [ ] T020 [US6] `experiments/E6/README.md`

## Phase 8: Report

- [ ] T021 Export tables/graphs into report and slides; verify all teardown done
