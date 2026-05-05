from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.note_repository import NoteRepository


@dataclass(frozen=True, slots=True)
class NoteEntry:
    id: str
    session_id: str | None
    text: str
    created_at: datetime

    @classmethod
    def create(cls, *, text: str, session_id: str | None = None, created_at: datetime | None = None) -> "NoteEntry":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        return cls(
            id=str(uuid4()),
            session_id=session_id,
            text=text,
            created_at=timestamp,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "text": self.text,
            "created_at": serialize_utc_timestamp(self.created_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "NoteEntry":
        return cls(
            id=str(data["id"]),
            session_id=str(data["session_id"]) if data.get("session_id") is not None else None,
            text=str(data["text"]),
            created_at=parse_utc_timestamp(str(data["created_at"])),
        )


class NoteMemory:
    """Thin service for local note capture persistence."""

    def __init__(self, repository: NoteRepository) -> None:
        self._repository = repository

    def add_note(self, text: str, *, session_id: str | None = None) -> NoteEntry:
        note = NoteEntry.create(text=text, session_id=session_id)
        self._repository.add(note)
        return note

    def list_notes(self, limit: int = 20) -> list[NoteEntry]:
        return list(self._repository.list_notes(limit=limit))

    def count_notes(self) -> int:
        return self._repository.count_notes()
