# Reasoning

Deterministic reasoning and decomposition components.

- `task_decomposer.py`: deterministic goal decomposition.
- `dependency_resolver.py`: dependency validation and ordering.
- `recovery_manager.py`: deterministic retry decisions.
- `reasoning_trace.py`: auditable trace model.
- `reasoning_engine.py`: orchestrates planning + coordination and emits trace events.

Reasoning remains explicit, bounded, and non-autonomous.
