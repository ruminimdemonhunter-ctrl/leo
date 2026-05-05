# Planning

Deterministic planning models and coordination flow.

- `plan_step.py`: typed step contract.
- `plan_graph.py`: ordered/dependency-aware plan graph.
- `planner.py`: goal-to-plan assembly and validation.
- `execution_coordinator.py`: safety-gated step execution through `ExecutionManager`.

Planning does not bypass safety validation and does not execute autonomously.
