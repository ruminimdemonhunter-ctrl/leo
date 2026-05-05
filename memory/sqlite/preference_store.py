from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from memory.core.preference_memory import PreferenceRecord


class PreferenceStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def set(self, preference: PreferenceRecord) -> PreferenceRecord:
        existing = self.get(preference.category, preference.key)
        stored = preference
        if existing is not None and existing.preference_id != preference.preference_id:
            stored = PreferenceRecord(
                preference_id=existing.preference_id,
                category=preference.category,
                key=preference.key,
                value=preference.value,
                description=preference.description,
                created_at=existing.created_at,
                updated_at=preference.updated_at,
            )
        data = stored.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO preferences (
                    preference_id, category, key, value, description, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(category, key) DO UPDATE SET
                    preference_id = excluded.preference_id,
                    value = excluded.value,
                    description = excluded.description,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at
                """,
                (
                    data["preference_id"],
                    data["category"],
                    data["key"],
                    json.dumps(data["value"]),
                    data["description"],
                    data["created_at"],
                    data["updated_at"],
                ),
            )
        return stored

    def get(self, category: str, key: str) -> PreferenceRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT preference_id, category, key, value, description, created_at, updated_at
                FROM preferences
                WHERE category = ? AND key = ?
                LIMIT 1
                """,
                (category, key),
            ).fetchone()
        return _row_to_preference(row) if row is not None else None

    def list_preferences(self, category: str | None = None) -> tuple[PreferenceRecord, ...]:
        query = """
            SELECT preference_id, category, key, value, description, created_at, updated_at
            FROM preferences
        """
        parameters: tuple[object, ...] = ()
        if category is not None:
            query += " WHERE category = ?"
            parameters = (category,)
        query += " ORDER BY category ASC, key ASC"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(_row_to_preference(row) for row in rows)

    def delete(self, preference_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM preferences WHERE preference_id = ?", (preference_id,))
        return cursor.rowcount > 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS preferences (
                    preference_id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    description TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(category, key)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_preferences_category_key ON preferences(category, key)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_preference(row: tuple[object, ...]) -> PreferenceRecord:
    return PreferenceRecord.from_dict(
        {
            "preference_id": row[0],
            "category": row[1],
            "key": row[2],
            "value": json.loads(str(row[3])),
            "description": row[4],
            "created_at": row[5],
            "updated_at": row[6],
        }
    )
