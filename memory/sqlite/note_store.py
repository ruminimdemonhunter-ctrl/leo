from __future__ import annotations

import sqlite3
from pathlib import Path

from memory.core.note_memory import NoteEntry


class NoteStore:
    """SQLite table access for local CLI note capture."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def add(self, note: NoteEntry) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO notes (
                    id,
                    session_id,
                    text,
                    created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    note.id,
                    note.session_id,
                    note.text,
                    note.to_dict()["created_at"],
                ),
            )

    def list_notes(self, limit: int = 20) -> tuple[NoteEntry, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, text, created_at
                FROM notes
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return tuple(_row_to_note(row) for row in rows)

    def count_notes(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) FROM notes").fetchone()
        return int(row[0]) if row is not None else 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id TEXT PRIMARY KEY,
                    session_id TEXT,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_notes_created_at ON notes(created_at DESC)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_notes_session_id ON notes(session_id)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_note(row: tuple[object, ...]) -> NoteEntry:
    return NoteEntry.from_dict(
        {
            "id": row[0],
            "session_id": row[1],
            "text": row[2],
            "created_at": row[3],
        }
    )
