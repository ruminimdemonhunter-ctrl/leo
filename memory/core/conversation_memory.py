from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from memory.repositories.conversation_repository import ConversationRepository


@dataclass(frozen=True, slots=True)
class ConversationTurn:
    id: str
    session_id: str
    user_message: str
    assistant_response: str | None
    source: str
    provider: str | None
    model: str | None
    success: bool
    error: str | None
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        session_id: str,
        user_message: str,
        source: str,
        assistant_response: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        success: bool,
        error: str | None = None,
        created_at: datetime | None = None,
    ) -> "ConversationTurn":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        return cls(
            id=str(uuid4()),
            session_id=session_id,
            user_message=user_message,
            assistant_response=assistant_response,
            source=source,
            provider=provider,
            model=model,
            success=success,
            error=error,
            created_at=timestamp,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "user_message": self.user_message,
            "assistant_response": self.assistant_response,
            "source": self.source,
            "provider": self.provider,
            "model": self.model,
            "success": self.success,
            "error": self.error,
            "created_at": serialize_utc_timestamp(self.created_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ConversationTurn":
        return cls(
            id=str(data["id"]),
            session_id=str(data["session_id"]),
            user_message=str(data["user_message"]),
            assistant_response=str(data["assistant_response"]) if data.get("assistant_response") is not None else None,
            source=str(data["source"]),
            provider=str(data["provider"]) if data.get("provider") is not None else None,
            model=str(data["model"]) if data.get("model") is not None else None,
            success=bool(data["success"]),
            error=str(data["error"]) if data.get("error") is not None else None,
            created_at=parse_utc_timestamp(str(data["created_at"])),
        )


class ConversationMemory:
    """Thin service for durable conversation turn persistence."""

    def __init__(self, repository: ConversationRepository) -> None:
        self._repository = repository

    def persist_turn(self, turn: ConversationTurn) -> None:
        self._repository.persist(turn)

    def get_recent_turns(self, limit: int = 20) -> list[ConversationTurn]:
        return list(self._repository.get_recent_turns(limit=limit))

    def get_turns_by_session(self, session_id: str, limit: int = 20) -> list[ConversationTurn]:
        return list(self._repository.get_turns_by_session(session_id, limit=limit))

    def get_stats(self, current_session_id: str | None = None) -> dict[str, object]:
        return dict(self._repository.get_stats(current_session_id=current_session_id))

    def list_sessions(self, limit: int = 10) -> list[dict[str, object]]:
        return list(self._repository.list_sessions(limit=limit))

    def clear_session(self, session_id: str) -> int:
        return self._repository.clear_session(session_id)

    @property
    def db_path(self) -> str:
        return str(self._repository.db_path)


def serialize_utc_timestamp(timestamp: datetime) -> str:
    return timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_utc_timestamp(value: str) -> datetime:
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(normalized).astimezone(UTC)
