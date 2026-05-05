from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from memory.core.memory_record import MemoryRecord


class EpisodicMemory:
    """SQLite-backed historical memory for requests, tasks, executions, and context records."""

    def __init__(self, db_path: str | Path, *, default_recent_limit: int = 100) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._default_recent_limit = default_recent_limit
        self._ensure_schema()

    def append_record(self, record: MemoryRecord) -> None:
        payload = json.dumps(record.to_dict(), sort_keys=True)
        tags_json = json.dumps(list(record.tags))
        task_id = _extract_task_id(record)

        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO episodic_memory_records
                (record_id, memory_type, source, timestamp, tags_json, task_id, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.record_id,
                    record.memory_type,
                    record.source,
                    record.timestamp.isoformat(),
                    tags_json,
                    task_id,
                    payload,
                ),
            )

    def query_recent_history(self, limit: int | None = None) -> tuple[MemoryRecord, ...]:
        bounded_limit = limit if limit is not None else self._default_recent_limit
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM episodic_memory_records ORDER BY timestamp DESC LIMIT ?",
                (bounded_limit,),
            ).fetchall()

        return tuple(MemoryRecord.from_dict(json.loads(str(row[0]))) for row in rows)

    def query_by_tags(self, tags: tuple[str, ...]) -> tuple[MemoryRecord, ...]:
        if not tags:
            return ()

        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload, tags_json FROM episodic_memory_records ORDER BY timestamp DESC"
            ).fetchall()

        required = set(tags)
        matches: list[MemoryRecord] = []
        for row in rows:
            record_tags = set(json.loads(str(row[1])))
            if required.issubset(record_tags):
                matches.append(MemoryRecord.from_dict(json.loads(str(row[0]))))

        return tuple(matches)

    def query_by_task_id(self, task_id: str) -> tuple[MemoryRecord, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM episodic_memory_records WHERE task_id = ? ORDER BY timestamp DESC",
                (task_id,),
            ).fetchall()

        return tuple(MemoryRecord.from_dict(json.loads(str(row[0]))) for row in rows)

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS episodic_memory_records (
                    record_id TEXT PRIMARY KEY,
                    memory_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    task_id TEXT,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_episodic_timestamp ON episodic_memory_records(timestamp DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_episodic_task_id ON episodic_memory_records(task_id)"
            )
            self._run_migrations_placeholder(connection)

    @staticmethod
    def _run_migrations_placeholder(connection: sqlite3.Connection) -> None:
        _ = connection

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _extract_task_id(record: MemoryRecord) -> str | None:
    task_id = record.metadata.get("task_id")
    if task_id is not None:
        return str(task_id)

    payload_task_id = record.payload.get("source_task_id")
    if payload_task_id is not None:
        return str(payload_task_id)

    nested = record.payload.get("task")
    if isinstance(nested, dict) and nested.get("task_id") is not None:
        return str(nested.get("task_id"))

    return None
