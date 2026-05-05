from __future__ import annotations

import sqlite3
from pathlib import Path

from memory.core.workflow_pattern_memory import WorkflowPatternRecord


class WorkflowPatternStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def upsert(self, pattern: WorkflowPatternRecord) -> WorkflowPatternRecord:
        data = pattern.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO workflow_patterns (
                    pattern_id, workflow_id, workflow_name, associated_project_id,
                    usage_count, success_count, failure_count, skipped_step_count,
                    last_used_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(workflow_id) DO UPDATE SET
                    pattern_id = excluded.pattern_id,
                    workflow_name = excluded.workflow_name,
                    associated_project_id = excluded.associated_project_id,
                    usage_count = excluded.usage_count,
                    success_count = excluded.success_count,
                    failure_count = excluded.failure_count,
                    skipped_step_count = excluded.skipped_step_count,
                    last_used_at = excluded.last_used_at,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at
                """,
                (
                    data["pattern_id"],
                    data["workflow_id"],
                    data["workflow_name"],
                    data["associated_project_id"],
                    data["usage_count"],
                    data["success_count"],
                    data["failure_count"],
                    data["skipped_step_count"],
                    data["last_used_at"],
                    data["created_at"],
                    data["updated_at"],
                ),
            )
        return pattern

    def list_patterns(self, project_id: str | None = None) -> tuple[WorkflowPatternRecord, ...]:
        query = """
            SELECT pattern_id, workflow_id, workflow_name, associated_project_id,
                   usage_count, success_count, failure_count, skipped_step_count,
                   last_used_at, created_at, updated_at
            FROM workflow_patterns
        """
        parameters: tuple[object, ...] = ()
        if project_id is not None:
            query += " WHERE associated_project_id = ?"
            parameters = (project_id,)
        query += " ORDER BY updated_at DESC, workflow_name ASC"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(_row_to_pattern(row) for row in rows)

    def get(self, pattern_id: str) -> WorkflowPatternRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT pattern_id, workflow_id, workflow_name, associated_project_id,
                       usage_count, success_count, failure_count, skipped_step_count,
                       last_used_at, created_at, updated_at
                FROM workflow_patterns
                WHERE pattern_id = ?
                LIMIT 1
                """,
                (pattern_id,),
            ).fetchone()
        return _row_to_pattern(row) if row is not None else None

    def get_by_workflow_id(self, workflow_id: str) -> WorkflowPatternRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT pattern_id, workflow_id, workflow_name, associated_project_id,
                       usage_count, success_count, failure_count, skipped_step_count,
                       last_used_at, created_at, updated_at
                FROM workflow_patterns
                WHERE workflow_id = ?
                LIMIT 1
                """,
                (workflow_id,),
            ).fetchone()
        return _row_to_pattern(row) if row is not None else None

    def delete(self, pattern_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM workflow_patterns WHERE pattern_id = ?", (pattern_id,))
        return cursor.rowcount > 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS workflow_patterns (
                    pattern_id TEXT PRIMARY KEY,
                    workflow_id TEXT NOT NULL UNIQUE,
                    workflow_name TEXT NOT NULL,
                    associated_project_id TEXT,
                    usage_count INTEGER NOT NULL,
                    success_count INTEGER NOT NULL,
                    failure_count INTEGER NOT NULL,
                    skipped_step_count INTEGER NOT NULL,
                    last_used_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_workflow_patterns_project ON workflow_patterns(associated_project_id)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_pattern(row: tuple[object, ...]) -> WorkflowPatternRecord:
    return WorkflowPatternRecord.from_dict(
        {
            "pattern_id": row[0],
            "workflow_id": row[1],
            "workflow_name": row[2],
            "associated_project_id": row[3],
            "usage_count": row[4],
            "success_count": row[5],
            "failure_count": row[6],
            "skipped_step_count": row[7],
            "last_used_at": row[8],
            "created_at": row[9],
            "updated_at": row[10],
        }
    )
