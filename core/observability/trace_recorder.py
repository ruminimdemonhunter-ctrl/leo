from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from uuid import uuid4

from core.events import Event


class TraceKind(str, Enum):
    EVENT = "event"
    EXECUTION = "execution"
    REASONING = "reasoning"


@dataclass(frozen=True, slots=True)
class TraceEntry:
    trace_id: str
    kind: TraceKind
    name: str
    timestamp: datetime
    payload: dict[str, object] = field(default_factory=dict)
    correlation_id: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def create(
        cls,
        *,
        kind: TraceKind,
        name: str,
        payload: dict[str, object] | None = None,
        correlation_id: str | None = None,
        tags: tuple[str, ...] = (),
    ) -> "TraceEntry":
        return cls(
            trace_id=str(uuid4()),
            kind=kind,
            name=name,
            timestamp=datetime.now(UTC),
            payload=dict(payload or {}),
            correlation_id=correlation_id,
            tags=tags,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "trace_id": self.trace_id,
            "kind": self.kind.value,
            "name": self.name,
            "timestamp": self.timestamp.isoformat(),
            "payload": self.payload,
            "correlation_id": self.correlation_id,
            "tags": list(self.tags),
        }


class TraceRecorder:
    """Lightweight in-memory recorder for event, execution, and reasoning traces."""

    def __init__(self) -> None:
        self._entries: list[TraceEntry] = []

    def record_event(self, event: Event, *, stage: str = "dispatch") -> TraceEntry:
        return self.record(
            kind=TraceKind.EVENT,
            name=event.event_type,
            payload={"event_id": event.event_id, "source": event.source, "stage": stage},
            correlation_id=event.correlation_id,
            tags=event.tags,
        )

    def record_execution(
        self,
        *,
        action_id: str,
        execution_id: str | None,
        success: bool,
        duration_ms: float | None = None,
    ) -> TraceEntry:
        return self.record(
            kind=TraceKind.EXECUTION,
            name="execution.result",
            payload={
                "action_id": action_id,
                "execution_id": execution_id,
                "success": success,
                "duration_ms": duration_ms,
            },
            correlation_id=action_id,
        )

    def record_reasoning_trace(self, trace: object) -> TraceEntry:
        if hasattr(trace, "to_dict"):
            payload = trace.to_dict()
        elif isinstance(trace, dict):
            payload = dict(trace)
        else:
            payload = {"value": str(trace)}
        return self.record(
            kind=TraceKind.REASONING,
            name="reasoning.trace",
            payload=payload,
            correlation_id=str(payload.get("trace_id")) if isinstance(payload, dict) else None,
        )

    def record(
        self,
        *,
        kind: TraceKind,
        name: str,
        payload: dict[str, object] | None = None,
        correlation_id: str | None = None,
        tags: tuple[str, ...] = (),
    ) -> TraceEntry:
        entry = TraceEntry.create(
            kind=kind,
            name=name,
            payload=payload,
            correlation_id=correlation_id,
            tags=tags,
        )
        self._entries.append(entry)
        return entry

    def entries(self, *, kind: TraceKind | None = None) -> tuple[TraceEntry, ...]:
        if kind is None:
            return tuple(self._entries)
        return tuple(entry for entry in self._entries if entry.kind == kind)
