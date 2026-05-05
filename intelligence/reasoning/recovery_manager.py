from __future__ import annotations

from dataclasses import dataclass

from core.events import Event, EventBus
from core.shared.enums import EventType


@dataclass(frozen=True, slots=True)
class RecoveryDecision:
    should_retry: bool
    next_retry_count: int
    reason: str


class RecoveryManager:
    """Deterministic retry and recovery policy manager for failed plan steps."""

    def __init__(self, event_bus: EventBus, *, max_retries: int = 1) -> None:
        self._event_bus = event_bus
        self._max_retries = max_retries
        self._failed_steps: dict[str, int] = {}

    def decide_retry(self, *, step_id: str, current_retry_count: int, error: str | None) -> RecoveryDecision:
        self._failed_steps[step_id] = self._failed_steps.get(step_id, 0) + 1

        if current_retry_count >= self._max_retries:
            return RecoveryDecision(
                should_retry=False,
                next_retry_count=current_retry_count,
                reason="Retry limit reached",
            )

        self._event_bus.dispatch(
            Event.create(
                source="recovery.manager",
                event_type=EventType.RECOVERY_TRIGGERED.value,
                payload={
                    "step_id": step_id,
                    "current_retry_count": current_retry_count,
                    "error": error,
                },
            )
        )
        return RecoveryDecision(
            should_retry=True,
            next_retry_count=current_retry_count + 1,
            reason="Retry scheduled by deterministic recovery policy",
        )

    def failed_step_count(self, step_id: str) -> int:
        return self._failed_steps.get(step_id, 0)
