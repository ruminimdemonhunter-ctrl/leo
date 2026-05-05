from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from memory.core.project_memory_records import ProjectMemoryRecord


class ProjectMemoryStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def add(self, memory: ProjectMemoryRecord) -> ProjectMemoryRecord:
        data = memory.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO project_memories (
                    project_memory_id, project_id, memory_type, title, content, tags, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["project_memory_id"],
                    data["project_id"],
                    data["memory_type"],
                    data["title"],
                    data["content"],
                    json.dumps(data["tags"]),
                    data["created_at"],
                    data["updated_at"],
                ),
            )
        return memory

    def list_by_project(self, project_id: str, *, memory_type: str | None = None) -> tuple[ProjectMemoryRecord, ...]:
        query = """
            SELECT project_memory_id, project_id, memory_type, title, content, tags, created_at, updated_at
            FROM project_memories
            WHERE project_id = ?
        """
        parameters: tuple[object, ...] = (project_id,)
        if memory_type is not None:
            query += " AND memory_type = ?"
            parameters = (project_id, memory_type)
        query += " ORDER BY updated_at DESC, title ASC"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(_row_to_project_memory(row) for row in rows)

    def get(self, project_memory_id: str) -> ProjectMemoryRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT project_memory_id, project_id, memory_type, title, content, tags, created_at, updated_at
                FROM project_memories
                WHERE project_memory_id = ?
                LIMIT 1
                """,
                (project_memory_id,),
            ).fetchone()
        return _row_to_project_memory(row) if row is not None else None

    def delete(self, project_memory_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM project_memories WHERE project_memory_id = ?",
                (project_memory_id,),
            )
        return cursor.rowcount > 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS project_memories (
                    project_memory_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    memory_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_project_memories_project_id ON project_memories(project_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_project_memories_project_type ON project_memories(project_id, memory_type)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_project_memory(row: tuple[object, ...]) -> ProjectMemoryRecord:
    return ProjectMemoryRecord.from_dict(
        {
            "project_memory_id": row[0],
            "project_id": row[1],
            "memory_type": row[2],
            "title": row[3],
            "content": row[4],
            "tags": json.loads(str(row[5])),
            "created_at": row[6],
            "updated_at": row[7],
        }
    )
