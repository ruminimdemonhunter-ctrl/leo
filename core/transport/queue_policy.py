from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class OverflowStrategy(str, Enum):
    REJECT_NEW = "reject_new"
    DROP_NEXT = "drop_next"
    BACKPRESSURE = "backpressure"


class BackpressureStrategy(str, Enum):
    WAIT = "wait"
    FAIL_FAST = "fail_fast"


@dataclass(frozen=True, slots=True)
class QueuePolicy:
    """Bounded queue behavior for deterministic async transport."""

    capacity: int = 100
    overflow_strategy: OverflowStrategy = OverflowStrategy.REJECT_NEW
    backpressure_strategy: BackpressureStrategy = BackpressureStrategy.WAIT
    retry_limit: int = 3
    dead_letter_threshold: int = 3
    enqueue_timeout_seconds: float | None = None
    dequeue_timeout_seconds: float | None = None

    def __post_init__(self) -> None:
        if self.capacity <= 0:
            raise ValueError("Queue capacity must be greater than zero")
        if self.retry_limit < 0:
            raise ValueError("Retry limit cannot be negative")
        if self.dead_letter_threshold < 0:
            raise ValueError("Dead-letter threshold cannot be negative")

    def should_dead_letter(self, retry_count: int) -> bool:
        return retry_count >= self.dead_letter_threshold

    def can_retry(self, retry_count: int) -> bool:
        return retry_count <= self.retry_limit and not self.should_dead_letter(retry_count)
