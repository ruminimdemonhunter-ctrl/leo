from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from memory.core.workflow_memory import WorkflowRecord


class WorkflowStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def create(self, workflow: WorkflowRecord) -> WorkflowRecord:
        data = workflow.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO workflows (
                    workflow_id,
                    name,
                    description,
                    steps,
                    associated_project_id,
                    tags,
                    created_at,
                    updated_at,
                    last_used_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["workflow_id"],
                    data["name"],
                    data["description"],
                    json.dumps(data["steps"]),
                    data["associated_project_id"],
                    json.dumps(data["tags"]),
                    data["created_at"],
                    data["updated_at"],
                    data["last_used_at"],
                ),
            )
        return workflow

    def list_workflows(self) -> tuple[WorkflowRecord, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT workflow_id, name, description, steps, associated_project_id, tags, created_at, updated_at, last_used_at
                FROM workflows
                ORDER BY updated_at DESC, name ASC
                """
            ).fetchall()
        return tuple(_row_to_workflow(row) for row in rows)

    def get(self, workflow_id: str) -> WorkflowRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT workflow_id, name, description, steps, associated_project_id, tags, created_at, updated_at, last_used_at
                FROM workflows
                WHERE workflow_id = ?
                LIMIT 1
                """,
                (workflow_id,),
            ).fetchone()
        return _row_to_workflow(row) if row is not None else None

    def delete(self, workflow_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM workflows WHERE workflow_id = ?", (workflow_id,))
        return cursor.rowcount > 0

    def update(self, workflow_id: str, fields: dict[str, object]) -> WorkflowRecord | None:
        current = self.get(workflow_id)
        if current is None:
            return None
        updated = WorkflowRecord(
            workflow_id=current.workflow_id,
            name=str(fields.get("name", current.name)),
            description=str(fields.get("description", current.description)),
            steps=tuple(fields.get("steps", current.steps)),
            associated_project_id=fields.get("associated_project_id", current.associated_project_id),
            tags=tuple(fields.get("tags", current.tags)),
            created_at=current.created_at,
            updated_at=fields.get("updated_at", current.updated_at),
            last_used_at=fields.get("last_used_at", current.last_used_at),
        )
        data = updated.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE workflows
                SET name = ?, description = ?, steps = ?, associated_project_id = ?, tags = ?, updated_at = ?, last_used_at = ?
                WHERE workflow_id = ?
                """,
                (
                    data["name"],
                    data["description"],
                    json.dumps(data["steps"]),
                    data["associated_project_id"],
                    json.dumps(data["tags"]),
                    data["updated_at"],
                    data["last_used_at"],
                    workflow_id,
                ),
            )
        return updated

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS workflows (
                    workflow_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    steps TEXT NOT NULL,
                    associated_project_id TEXT,
                    tags TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_used_at TEXT
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_workflows_updated_at ON workflows(updated_at DESC)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_workflow(row: tuple[object, ...]) -> WorkflowRecord:
    return WorkflowRecord.from_dict(
        {
            "workflow_id": row[0],
            "name": row[1],
            "description": row[2],
            "steps": json.loads(str(row[3])),
            "associated_project_id": row[4],
            "tags": json.loads(str(row[5])),
            "created_at": row[6],
            "updated_at": row[7],
            "last_used_at": row[8],
        }
    )
