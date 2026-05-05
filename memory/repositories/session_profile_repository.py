from __future__ import annotations

from pathlib import Path

from memory.core.session_profile_memory import SessionProfileRecord
from memory.sqlite.session_profile_store import SessionProfileStore


class SessionProfileRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = SessionProfileStore(db_path)

    def create(self, profile: SessionProfileRecord) -> SessionProfileRecord:
        return self._store.create(profile)

    def list_profiles(self) -> tuple[SessionProfileRecord, ...]:
        return self._store.list_profiles()

    def get(self, profile_id: str) -> SessionProfileRecord | None:
        return self._store.get(profile_id)

    def delete(self, profile_id: str) -> bool:
        return self._store.delete(profile_id)
