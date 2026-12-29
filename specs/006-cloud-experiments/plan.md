# Implementation Plan: Cloud Experiments

**Branch**: `006-cloud-experiments` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

Locust scenarios run as a one-off ECS task; FIS templates inject faults; a Python
collector pulls CloudWatch metrics (GetMetricData) and Locust CSVs into
`experiments/E<n>/<run-id>/` and renders graphs with matplotlib. E3 uses a scenario
runner hitting chat-api with each model configured via env var.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Locust, boto3, pandas, matplotlib, AWS FIS, CloudWatch

**Storage**: results in git (`experiments/`), large raw files in S3 `xop-experiments` bucket if > 5 MB

**Testing**: dry-run mode for each script against local docker-compose

**Target Platform**: AWS ap-south-1 (+ a temporary second region for E5, which the organization policy must allow first)

**Project Type**: scripts

**Constraints**: experiment budget ≤ $25; teardown mandatory

## Constitution Check

| Principle | Status | Note |
|---|---|---|
| I. Model-as-a-Service | PASS | MockProvider for load |
| VI. Cost-aware | PASS | Per-experiment cost estimate and measurement |
| VIII. Measured claims | PASS | This feature implements it |

## Project Structure

```text
loadtest/
├── locustfile.py            # sign-in token pool, create conversation, send message, read SSE to done
├── scenarios/e3/{uz,ru,en}.jsonl
└── Dockerfile               # ARM64 Locust image, run as ECS task
experiments/
├── collect.py               # CloudWatch GetMetricData → CSV
├── plot.py
├── E1/ … E6/README.md + runs/
infra/modules/experiments/   # FIS templates (stop 50% tasks, RDS failover), Locust task def, IAM for FIS
```

## Complexity Tracking

No violations.
