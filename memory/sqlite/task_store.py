from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from memory.core.task_memory import LocalTask


class TaskStore:
    """SQLite table access for local CLI task capture."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def add(self, task: LocalTask) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO tasks (
                    task_id,
                    status,
                    updated_at,
                    payload,
                    id,
                    session_id,
                    text,
                    created_at,
                    completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.id,
                    task.status,
                    _updated_at_for_task(task),
                    "{}",
                    task.id,
                    task.session_id,
                    task.text,
                    task.to_dict()["created_at"],
                    task.to_dict()["completed_at"],
                ),
            )

    def list_tasks(self, limit: int = 20) -> tuple[LocalTask, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT COALESCE(id, task_id), session_id, text, status, created_at, completed_at
                FROM tasks
                WHERE text IS NOT NULL
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return tuple(_row_to_task(row) for row in rows)

    def mark_done(self, identifier: str, *, visible_limit: int = 20) -> LocalTask | None:
        task = self._resolve_task(identifier, visible_limit=visible_limit)
        if task is None or task.status != "open":
            return None

        completed = LocalTask(
            id=task.id,
            session_id=task.session_id,
            text=task.text,
            status="done",
            created_at=task.created_at,
            completed_at=datetime.now(UTC),
        )
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE tasks
                SET status = ?, updated_at = ?, completed_at = ?
                WHERE (id = ? OR task_id = ?) AND text IS NOT NULL
                """,
                (
                    completed.status,
                    _updated_at_for_task(completed),
                    completed.to_dict()["completed_at"],
                    completed.id,
                    completed.id,
                ),
            )
        return completed

    def count_open_tasks(self) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM tasks WHERE text IS NOT NULL AND status = 'open'"
            ).fetchone()
        return int(row[0]) if row is not None else 0

    def delete_tasks_by_ids(self, ids: list[str]) -> int:
        if not ids:
            return 0

        placeholders = ", ".join("?" for _ in ids)
        with self._connect() as connection:
            cursor = connection.execute(
                f"DELETE FROM tasks WHERE text IS NOT NULL AND status = 'open' AND COALESCE(id, task_id) IN ({placeholders})",
                tuple(ids),
            )
            deleted = cursor.rowcount
        return max(int(deleted), 0)

    def _resolve_task(self, identifier: str, *, visible_limit: int) -> LocalTask | None:
        normalized = identifier.strip()
        if not normalized:
            return None
        if normalized.isdigit():
            open_tasks = [task for task in self.list_tasks(limit=visible_limit) if task.status == "open"]
            index = int(normalized) - 1
            if index < 0 or index >= len(open_tasks):
                return None
            return open_tasks[index]

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT COALESCE(id, task_id), session_id, text, status, created_at, completed_at
                FROM tasks
                WHERE text IS NOT NULL AND (id = ? OR task_id = ?)
                LIMIT 1
                """,
                (normalized, normalized),
            ).fetchone()
        return _row_to_task(row) if row is not None else None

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
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_local_created_at ON tasks(created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_local_session_id ON tasks(session_id)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_task(row: tuple[object, ...]) -> LocalTask:
    return LocalTask.from_dict(
        {
            "id": row[0],
            "session_id": row[1],
            "text": row[2],
            "status": row[3],
            "created_at": row[4],
            "completed_at": row[5],
        }
    )


def _updated_at_for_task(task: LocalTask) -> str:
    return task.completed_at.astimezone(UTC).isoformat().replace("+00:00", "Z") if task.completed_at else task.to_dict()[
        "created_at"
    ]
