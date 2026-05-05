from __future__ import annotations

from pathlib import Path

from memory.core.note_memory import NoteEntry
from memory.sqlite.note_store import NoteStore


class NoteRepository:
    """Repository facade for local note capture."""

    def __init__(self, db_path: str | Path) -> None:
        self._store = NoteStore(db_path)

    def add(self, note: NoteEntry) -> None:
        self._store.add(note)

    def list_notes(self, limit: int = 20) -> tuple[NoteEntry, ...]:
        return self._store.list_notes(limit=limit)

    def count_notes(self) -> int:
        return self._store.count_notes()
