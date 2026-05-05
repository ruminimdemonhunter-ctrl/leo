from __future__ import annotations

from pathlib import Path

from memory.core.preference_memory import PreferenceRecord
from memory.sqlite.preference_store import PreferenceStore


class PreferenceRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = PreferenceStore(db_path)

    def set(self, preference: PreferenceRecord) -> PreferenceRecord:
        return self._store.set(preference)

    def get(self, category: str, key: str) -> PreferenceRecord | None:
        return self._store.get(category, key)

    def list_preferences(self, category: str | None = None) -> tuple[PreferenceRecord, ...]:
        return self._store.list_preferences(category)

    def delete(self, preference_id: str) -> bool:
        return self._store.delete(preference_id)
