from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from memory.core.routine_memory import RoutineRecord


class RoutineStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def create(self, routine: RoutineRecord) -> RoutineRecord:
        data = routine.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO routines (
                    routine_id, name, description, steps, tags, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["routine_id"],
                    data["name"],
                    data["description"],
                    json.dumps(data["steps"]),
                    json.dumps(data["tags"]),
                    data["created_at"],
                    data["updated_at"],
                ),
            )
        return routine

    def list_routines(self) -> tuple[RoutineRecord, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT routine_id, name, description, steps, tags, created_at, updated_at
                FROM routines
                ORDER BY updated_at DESC, name ASC
                """
            ).fetchall()
        return tuple(_row_to_routine(row) for row in rows)

    def get(self, routine_id: str) -> RoutineRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT routine_id, name, description, steps, tags, created_at, updated_at
                FROM routines
                WHERE routine_id = ?
                LIMIT 1
                """,
                (routine_id,),
            ).fetchone()
        return _row_to_routine(row) if row is not None else None

    def delete(self, routine_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM routines WHERE routine_id = ?", (routine_id,))
        return cursor.rowcount > 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS routines (
                    routine_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    steps TEXT NOT NULL,
                    tags TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_routines_updated_at ON routines(updated_at DESC)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_routine(row: tuple[object, ...]) -> RoutineRecord:
    return RoutineRecord.from_dict(
        {
            "routine_id": row[0],
            "name": row[1],
            "description": row[2],
            "steps": json.loads(str(row[3])),
            "tags": json.loads(str(row[4])),
            "created_at": row[5],
            "updated_at": row[6],
        }
    )
