from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from memory.core.contact_memory import ContactMemoryRecord, normalize_contact_query


class ContactStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def create(self, record: ContactMemoryRecord) -> ContactMemoryRecord:
        data = record.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO contact_memories (
                    contact_id, display_name, aliases, preferred_channel,
                    channel_hint, notes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["contact_id"],
                    data["display_name"],
                    json.dumps(data["aliases"]),
                    data["preferred_channel"],
                    data["channel_hint"],
                    data["notes"],
                    data["created_at"],
                    data["updated_at"],
                ),
            )
        return record

    def list_contacts(self) -> tuple[ContactMemoryRecord, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT contact_id, display_name, aliases, preferred_channel,
                       channel_hint, notes, created_at, updated_at
                FROM contact_memories
                ORDER BY display_name ASC
                """
            ).fetchall()
        return tuple(_row_to_record(row) for row in rows)

    def get(self, contact_id: str) -> ContactMemoryRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT contact_id, display_name, aliases, preferred_channel,
                       channel_hint, notes, created_at, updated_at
                FROM contact_memories
                WHERE contact_id = ?
                LIMIT 1
                """,
                (contact_id,),
            ).fetchone()
        return _row_to_record(row) if row is not None else None

    def find(self, query: str) -> tuple[ContactMemoryRecord, ...]:
        normalized_query = normalize_contact_query(query)
        results = [
            record
            for record in self.list_contacts()
            if normalized_query in normalize_contact_query(record.display_name)
            or any(normalized_query in normalize_contact_query(alias) for alias in record.aliases)
        ]
        return tuple(results)

    def delete(self, contact_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM contact_memories WHERE contact_id = ?", (contact_id,))
        return cursor.rowcount > 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS contact_memories (
                    contact_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    aliases TEXT NOT NULL,
                    preferred_channel TEXT,
                    channel_hint TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_record(row: tuple[object, ...]) -> ContactMemoryRecord:
    return ContactMemoryRecord.from_dict(
        {
            "contact_id": row[0],
            "display_name": row[1],
            "aliases": json.loads(str(row[2])),
            "preferred_channel": row[3],
            "channel_hint": row[4],
            "notes": row[5],
            "created_at": row[6],
            "updated_at": row[7],
        }
    )
