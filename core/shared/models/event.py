from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Iterable
from uuid import uuid4

from core.shared.constants import EVENT_SCHEMA_VERSION
from core.shared.enums.event_enums import EventPriority
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    timestamp: datetime
    source: str
    event_type: str
    payload: JSONDict = field(default_factory=dict)
    priority: EventPriority = EventPriority.NORMAL
    schema_version: str = EVENT_SCHEMA_VERSION
    correlation_id: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def create(
        cls,
        *,
        source: str,
        event_type: str,
        payload: JSONDict | None = None,
        priority: EventPriority = EventPriority.NORMAL,
        schema_version: str = EVENT_SCHEMA_VERSION,
        correlation_id: str | None = None,
        tags: Iterable[str] | None = None,
    ) -> "Event":
        event_id = str(uuid4())
        return cls(
            event_id=event_id,
            timestamp=datetime.now(UTC),
            source=source,
            event_type=event_type,
            payload=payload or {},
            priority=priority,
            schema_version=schema_version,
            correlation_id=correlation_id or event_id,
            tags=tuple(tags or ()),
        )

    def to_dict(self) -> JSONDict:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
            "event_type": self.event_type,
            "payload": self.payload,
            "priority": int(self.priority),
            "schema_version": self.schema_version,
            "correlation_id": self.correlation_id,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "Event":
        raw_priority = data.get("priority", EventPriority.NORMAL)
        if isinstance(raw_priority, EventPriority):
            priority = raw_priority
        else:
            priority = EventPriority(int(raw_priority))

        correlation_id = data.get("correlation_id")
        event_id = str(data["event_id"])
        return cls(
            event_id=event_id,
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            source=str(data["source"]),
            event_type=str(data["event_type"]),
            payload=dict(data.get("payload", {})),
            priority=priority,
            schema_version=str(data.get("schema_version", EVENT_SCHEMA_VERSION)),
            correlation_id=str(correlation_id) if correlation_id is not None else event_id,
            tags=tuple(str(tag) for tag in data.get("tags", [])),
        )
