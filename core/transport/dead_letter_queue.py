from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from core.transport.message_queue import QueuedMessage


@dataclass(frozen=True, slots=True)
class DeadLetterRecord:
    record_id: str
    message: QueuedMessage
    reason: str
    failed_at: datetime
    retry_count: int
    metadata: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "record_id": self.record_id,
            "message_id": self.message.message_id,
            "event_id": self.message.event.event_id,
            "event_type": self.message.event.event_type,
            "reason": self.reason,
            "failed_at": self.failed_at.isoformat(),
            "retry_count": self.retry_count,
            "metadata": self.metadata,
        }


class DeadLetterQueue:
    """In-memory inspection store for failed transport messages."""

    def __init__(self) -> None:
        self._records: list[DeadLetterRecord] = []

    def add(
        self,
        message: QueuedMessage,
        *,
        reason: str,
        metadata: dict[str, object] | None = None,
    ) -> DeadLetterRecord:
        record = DeadLetterRecord(
            record_id=str(uuid4()),
            message=message,
            reason=reason,
            failed_at=datetime.now(UTC),
            retry_count=message.retry_count,
            metadata=dict(metadata or {}),
        )
        self._records.append(record)
        return record

    def list_records(self) -> tuple[DeadLetterRecord, ...]:
        return tuple(self._records)

    def get(self, record_id: str) -> DeadLetterRecord | None:
        for record in self._records:
            if record.record_id == record_id:
                return record
        return None

    def by_event_type(self, event_type: str) -> tuple[DeadLetterRecord, ...]:
        return tuple(record for record in self._records if record.message.event.event_type == event_type)

    def clear(self) -> None:
        self._records.clear()
