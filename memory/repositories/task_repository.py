from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from core.shared.models import Task
from memory.core.task_memory import LocalTask
from memory.sqlite.task_store import TaskStore


class TaskRepository:
    """SQLite-backed task persistence repository with migration hooks."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def persist(self, task: Task) -> None:
        payload = json.dumps(task.to_dict(), sort_keys=True)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO tasks (task_id, status, updated_at, payload)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    payload = excluded.payload
                """,
                (task.task_id, task.status.value, task.updated_at.isoformat(), payload),
            )

    def get(self, task_id: str) -> Task | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM tasks WHERE task_id = ? AND text IS NULL",
                (task_id,),
            ).fetchone()
        if row is None:
            return None
        return Task.from_dict(json.loads(str(row[0])))

    def recent(self, limit: int = 20) -> tuple[Task, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM tasks WHERE text IS NULL ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return tuple(Task.from_dict(json.loads(str(row[0]))) for row in rows)

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            existing_columns = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(tasks)").fetchall()
            }
            for column_name, column_definition in (
                ("id", "TEXT"),
                ("session_id", "TEXT"),
                ("text", "TEXT"),
                ("created_at", "TEXT"),
                ("completed_at", "TEXT"),
            ):
                if column_name not in existing_columns:
                    connection.execute(f"ALTER TABLE tasks ADD COLUMN {column_name} {column_definition}")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_tasks_updated_at ON tasks(updated_at DESC)")
            self._run_migrations_placeholder(connection)

    @staticmethod
    def _run_migrations_placeholder(connection: sqlite3.Connection) -> None:
        _ = connection

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


class LocalTaskRepository:
    """Repository facade for local CLI task capture."""

    def __init__(self, db_path: str | Path) -> None:
        self._store = TaskStore(db_path)

    def add(self, task: LocalTask) -> None:
        self._store.add(task)

    def list_tasks(self, limit: int = 20) -> tuple[LocalTask, ...]:
        return self._store.list_tasks(limit=limit)

    def mark_done(self, identifier: str, *, visible_limit: int = 20) -> LocalTask | None:
        return self._store.mark_done(identifier, visible_limit=visible_limit)

    def count_open_tasks(self) -> int:
        return self._store.count_open_tasks()

    def delete_tasks_by_ids(self, ids: list[str]) -> int:
        return self._store.delete_tasks_by_ids(ids)
