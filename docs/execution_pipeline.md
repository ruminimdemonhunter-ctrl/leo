# Execution Pipeline

Phase 5 extends execution with deterministic planning and coordination while preserving safety guarantees.

## Pipeline Stages

1. Goal received from orchestrator.
2. Plan created (`Planner`) and validated (`DependencyResolver`).
3. Steps coordinated (`ExecutionCoordinator`) in dependency order.
4. Each step converted to `ActionRequest`.
5. `ExecutionManager` applies safety/policy validation.
6. Execution result verified (`VerificationEngine`).
7. Step and plan events emitted.

## Coordination Guarantees

- coordinator never bypasses `ExecutionManager`
- safety validator always runs before adapter action
- blocked/failed dependencies mark downstream steps blocked
- retries are bounded and deterministic

## Plan Step Lifecycle

`pending -> ready -> running -> completed|failed|blocked`

Retry path:

- failed step evaluated by `RecoveryManager`
- if retry allowed, step returns to `ready` with incremented retry count
- if retry limit reached, step remains `failed`

## Auditing

Execution events:

- `plan.step.started`
- `plan.step.completed`
- `plan.step.failed`
- `plan.execution.completed`
- plus lower-level execution safety events (`action.*`)

Reasoning trace captures step transitions and verification outcomes for post-hoc review.
