from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class MetricKind(str, Enum):
    COUNTER = "counter"
    TIMING = "timing"
    QUEUE = "queue"
    SUBSYSTEM = "subsystem"


@dataclass(frozen=True, slots=True)
class MetricRecord:
    name: str
    kind: MetricKind
    value: float
    timestamp: datetime
    unit: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, object] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        name: str,
        kind: MetricKind,
        value: float,
        unit: str | None = None,
        tags: tuple[str, ...] = (),
        metadata: dict[str, object] | None = None,
    ) -> "MetricRecord":
        return cls(
            name=name,
            kind=kind,
            value=value,
            timestamp=datetime.now(UTC),
            unit=unit,
            tags=tags,
            metadata=dict(metadata or {}),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "kind": self.kind.value,
            "value": self.value,
            "timestamp": self.timestamp.isoformat(),
            "unit": self.unit,
            "tags": list(self.tags),
            "metadata": self.metadata,
        }


class MetricsRegistry:
    """In-memory typed metrics sink for runtime instrumentation."""

    def __init__(self) -> None:
        self._records: list[MetricRecord] = []
        self._counters: dict[str, float] = {}

    def increment_counter(
        self,
        name: str,
        amount: float = 1.0,
        *,
        tags: tuple[str, ...] = (),
        metadata: dict[str, object] | None = None,
    ) -> MetricRecord:
        self._counters[name] = self._counters.get(name, 0.0) + amount
        return self._append(
            name=name,
            kind=MetricKind.COUNTER,
            value=self._counters[name],
            tags=tags,
            metadata=metadata,
        )

    def record_timing(
        self,
        name: str,
        duration_ms: float,
        *,
        tags: tuple[str, ...] = (),
        metadata: dict[str, object] | None = None,
    ) -> MetricRecord:
        return self._append(
            name=name,
            kind=MetricKind.TIMING,
            value=duration_ms,
            unit="ms",
            tags=tags,
            metadata=metadata,
        )

    def record_queue_metric(
        self,
        queue_name: str,
        *,
        depth: int,
        capacity: int,
        metadata: dict[str, object] | None = None,
    ) -> MetricRecord:
        return self._append(
            name="queue.depth",
            kind=MetricKind.QUEUE,
            value=float(depth),
            unit="messages",
            tags=(queue_name,),
            metadata={"capacity": capacity, **dict(metadata or {})},
        )

    def record_subsystem_metric(
        self,
        subsystem: str,
        *,
        status: str,
        metadata: dict[str, object] | None = None,
    ) -> MetricRecord:
        return self._append(
            name="subsystem.status",
            kind=MetricKind.SUBSYSTEM,
            value=1.0,
            tags=(subsystem, status),
            metadata=dict(metadata or {}),
        )

    def records(self, *, kind: MetricKind | None = None) -> tuple[MetricRecord, ...]:
        if kind is None:
            return tuple(self._records)
        return tuple(record for record in self._records if record.kind == kind)

    def counter_value(self, name: str) -> float:
        return self._counters.get(name, 0.0)

    def latest(self, name: str) -> MetricRecord | None:
        for record in reversed(self._records):
            if record.name == name:
                return record
        return None

    def _append(
        self,
        *,
        name: str,
        kind: MetricKind,
        value: float,
        unit: str | None = None,
        tags: tuple[str, ...] = (),
        metadata: dict[str, object] | None = None,
    ) -> MetricRecord:
        record = MetricRecord.create(
            name=name,
            kind=kind,
            value=value,
            unit=unit,
            tags=tags,
            metadata=metadata,
        )
        self._records.append(record)
        return record
