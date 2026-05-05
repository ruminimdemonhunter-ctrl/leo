from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from core.events import Event
from core.observability.metrics_registry import MetricsRegistry


class RuntimeMetrics:
    """Convenience recorder for runtime-specific metric families."""

    def __init__(self, registry: MetricsRegistry | None = None) -> None:
        self.registry = registry or MetricsRegistry()

    def record_queue_depth(self, queue_name: str, *, depth: int, capacity: int) -> None:
        self.registry.record_queue_metric(queue_name, depth=depth, capacity=capacity)

    def record_event_latency(self, event: Event) -> None:
        latency_ms = (datetime.now(UTC) - event.timestamp).total_seconds() * 1000
        self.registry.record_timing(
            "event.latency",
            latency_ms,
            tags=(event.event_type,),
            metadata={"event_id": event.event_id, "source": event.source},
        )

    def record_execution_timing(self, *, action_type: str, execution_time_ms: float, success: bool) -> None:
        self.registry.record_timing(
            "execution.duration",
            execution_time_ms,
            tags=(action_type, "success" if success else "failure"),
        )

    def record_scheduler_stats(self, scheduler: Any) -> None:
        tasks = scheduler.list_tasks()
        self.registry.increment_counter("scheduler.snapshot", metadata={"task_count": len(tasks)})

    def record_retry(self, *, source: str) -> None:
        self.registry.increment_counter("runtime.retries", tags=(source,))

    def record_failure(self, *, source: str) -> None:
        self.registry.increment_counter("runtime.failures", tags=(source,))
