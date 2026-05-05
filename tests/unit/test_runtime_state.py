from __future__ import annotations

from core.runtime import RuntimeState, RuntimeStatus, SubsystemState, SubsystemStatus


def test_runtime_state_transitions_and_serialization() -> None:
    state = RuntimeState.create()
    state = state.with_status(RuntimeStatus.STARTING)
    state = state.with_subsystem(SubsystemState.create("orchestrator"))
    subsystem = state.subsystem("orchestrator")
    state = state.with_subsystem(subsystem.with_status(SubsystemStatus.RUNNING))
    state = state.with_status(RuntimeStatus.RUNNING)

    restored = RuntimeState.from_dict(state.to_dict())

    assert restored == state
    assert restored.status == RuntimeStatus.RUNNING
    assert restored.subsystem("orchestrator").status == SubsystemStatus.RUNNING
