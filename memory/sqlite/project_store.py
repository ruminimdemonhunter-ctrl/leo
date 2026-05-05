from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from memory.core.project_memory import ProjectWorkspace


class ProjectStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def save(self, *, name: str, path: str) -> ProjectWorkspace:
        existing = self.get_by_name(name)
        now = datetime.now(UTC)
        with self._connect() as connection:
            connection.execute("UPDATE project_workspaces SET is_current = 0")
            if existing is None:
                workspace = ProjectWorkspace.create(name=name, path=path, is_current=True, created_at=now, updated_at=now)
                data = workspace.to_dict()
                connection.execute(
                    """
                    INSERT INTO project_workspaces (id, name, path, is_current, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (data["id"], data["name"], data["path"], 1, data["created_at"], data["updated_at"]),
                )
                return workspace

            updated = ProjectWorkspace.create(
                name=existing.name,
                path=path,
                is_current=True,
                created_at=existing.created_at,
                updated_at=now,
            )
            connection.execute(
                """
                UPDATE project_workspaces
                SET path = ?, is_current = 1, updated_at = ?
                WHERE name = ?
                """,
                (path, updated.to_dict()["updated_at"], name),
            )
            return ProjectWorkspace(
                id=existing.id,
                name=existing.name,
                path=path,
                is_current=True,
                created_at=existing.created_at,
                updated_at=now,
            )

    def get_current(self) -> ProjectWorkspace | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, name, path, is_current, created_at, updated_at
                FROM project_workspaces
                WHERE is_current = 1
                LIMIT 1
                """
            ).fetchone()
        return _row_to_workspace(row) if row is not None else None

    def get_by_name(self, name: str) -> ProjectWorkspace | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, name, path, is_current, created_at, updated_at
                FROM project_workspaces
                WHERE name = ?
                LIMIT 1
                """,
                (name,),
            ).fetchone()
        return _row_to_workspace(row) if row is not None else None

    def get_by_id(self, project_id: str) -> ProjectWorkspace | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, name, path, is_current, created_at, updated_at
                FROM project_workspaces
                WHERE id = ?
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()
        return _row_to_workspace(row) if row is not None else None

    def list_projects(self) -> tuple[ProjectWorkspace, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, name, path, is_current, created_at, updated_at
                FROM project_workspaces
                ORDER BY is_current DESC, updated_at DESC, name ASC
                """
            ).fetchall()
        return tuple(_row_to_workspace(row) for row in rows)

    def select(self, name: str) -> ProjectWorkspace | None:
        existing = self.get_by_name(name)
        if existing is None:
            return None
        now = datetime.now(UTC)
        with self._connect() as connection:
            connection.execute("UPDATE project_workspaces SET is_current = 0")
            connection.execute(
                "UPDATE project_workspaces SET is_current = 1, updated_at = ? WHERE name = ?",
                (ProjectWorkspace.create(name=name, path=existing.path, updated_at=now).to_dict()["updated_at"], name),
            )
        return ProjectWorkspace(
            id=existing.id,
            name=existing.name,
            path=existing.path,
            is_current=True,
            created_at=existing.created_at,
            updated_at=now,
        )

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS project_workspaces (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    path TEXT NOT NULL,
                    is_current INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_project_workspaces_current ON project_workspaces(is_current)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_workspace(row: tuple[object, ...]) -> ProjectWorkspace:
    return ProjectWorkspace.from_dict(
        {
            "id": row[0],
            "name": row[1],
            "path": row[2],
            "is_current": bool(row[3]),
            "created_at": row[4],
            "updated_at": row[5],
        }
    )
