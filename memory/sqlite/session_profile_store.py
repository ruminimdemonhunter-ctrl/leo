from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from memory.core.session_profile_memory import SessionProfileRecord


class SessionProfileStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def create(self, profile: SessionProfileRecord) -> SessionProfileRecord:
        data = profile.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO session_profiles (
                    profile_id, name, description, apps, context_items,
                    associated_project_id, tags, created_at, updated_at, last_used_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["profile_id"],
                    data["name"],
                    data["description"],
                    json.dumps(data["apps"]),
                    json.dumps(data["context_items"]),
                    data["associated_project_id"],
                    json.dumps(data["tags"]),
                    data["created_at"],
                    data["updated_at"],
                    data["last_used_at"],
                ),
            )
        return profile

    def list_profiles(self) -> tuple[SessionProfileRecord, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT profile_id, name, description, apps, context_items,
                       associated_project_id, tags, created_at, updated_at, last_used_at
                FROM session_profiles
                ORDER BY updated_at DESC, name ASC
                """
            ).fetchall()
        return tuple(_row_to_profile(row) for row in rows)

    def get(self, profile_id: str) -> SessionProfileRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT profile_id, name, description, apps, context_items,
                       associated_project_id, tags, created_at, updated_at, last_used_at
                FROM session_profiles
                WHERE profile_id = ?
                LIMIT 1
                """,
                (profile_id,),
            ).fetchone()
        return _row_to_profile(row) if row is not None else None

    def delete(self, profile_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM session_profiles WHERE profile_id = ?", (profile_id,))
        return cursor.rowcount > 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS session_profiles (
                    profile_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    apps TEXT NOT NULL,
                    context_items TEXT NOT NULL,
                    associated_project_id TEXT,
                    tags TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_used_at TEXT
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_profile(row: tuple[object, ...]) -> SessionProfileRecord:
    return SessionProfileRecord.from_dict(
        {
            "profile_id": row[0],
            "name": row[1],
            "description": row[2],
            "apps": json.loads(str(row[3])),
            "context_items": json.loads(str(row[4])),
            "associated_project_id": row[5],
            "tags": json.loads(str(row[6])),
            "created_at": row[7],
            "updated_at": row[8],
            "last_used_at": row[9],
        }
    )
