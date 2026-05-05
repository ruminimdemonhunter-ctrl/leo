from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.task_repository import LocalTaskRepository


@dataclass(frozen=True, slots=True)
class LocalTask:
    id: str
    session_id: str | None
    text: str
    status: str
    created_at: datetime
    completed_at: datetime | None

    @classmethod
    def create(cls, *, text: str, session_id: str | None = None, created_at: datetime | None = None) -> "LocalTask":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        return cls(
            id=str(uuid4()),
            session_id=session_id,
            text=text,
            status="open",
            created_at=timestamp,
            completed_at=None,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "text": self.text,
            "status": self.status,
            "created_at": serialize_utc_timestamp(self.created_at),
            "completed_at": serialize_utc_timestamp(self.completed_at) if self.completed_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "LocalTask":
        completed_at = data.get("completed_at")
        return cls(
            id=str(data["id"]),
            session_id=str(data["session_id"]) if data.get("session_id") is not None else None,
            text=str(data["text"]),
            status=str(data["status"]),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            completed_at=parse_utc_timestamp(str(completed_at)) if completed_at else None,
        )


class TaskMemory:
    """Thin service for local task capture persistence."""

    def __init__(self, repository: LocalTaskRepository) -> None:
        self._repository = repository

    def add_task(self, text: str, *, session_id: str | None = None) -> LocalTask:
        task = LocalTask.create(text=text, session_id=session_id)
        self._repository.add(task)
        return task

    def list_tasks(self, limit: int = 20) -> list[LocalTask]:
        return list(self._repository.list_tasks(limit=limit))

    def complete_task(self, identifier: str, *, visible_limit: int = 20) -> LocalTask | None:
        return self._repository.mark_done(identifier, visible_limit=visible_limit)

    def count_open_tasks(self) -> int:
        return self._repository.count_open_tasks()

    def delete_tasks_by_ids(self, ids: list[str]) -> int:
        return self._repository.delete_tasks_by_ids(ids)
