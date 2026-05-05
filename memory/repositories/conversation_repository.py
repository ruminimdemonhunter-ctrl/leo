from __future__ import annotations

from pathlib import Path

from memory.core.conversation_memory import ConversationTurn
from memory.sqlite.conversation_store import ConversationStore


class ConversationRepository:
    """Repository facade for durable conversation turn history."""

    def __init__(self, db_path: str | Path) -> None:
        self._store = ConversationStore(db_path)

    def persist(self, turn: ConversationTurn) -> None:
        self._store.persist(turn)

    @property
    def db_path(self) -> Path:
        return self._store.db_path

    def get_recent_turns(self, limit: int = 20) -> tuple[ConversationTurn, ...]:
        return self._store.get_recent_turns(limit=limit)

    def get_turns_by_session(self, session_id: str, limit: int = 20) -> tuple[ConversationTurn, ...]:
        return self._store.get_turns_by_session(session_id, limit=limit)

    def get_stats(self, current_session_id: str | None = None) -> dict[str, object]:
        return self._store.get_stats(current_session_id=current_session_id)

    def list_sessions(self, limit: int = 10) -> list[dict[str, object]]:
        return self._store.list_sessions(limit=limit)

    def clear_session(self, session_id: str) -> int:
        return self._store.clear_session(session_id)
