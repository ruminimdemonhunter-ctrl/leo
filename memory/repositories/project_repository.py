from __future__ import annotations

from pathlib import Path

from memory.core.project_memory import ProjectWorkspace
from memory.sqlite.project_store import ProjectStore


class ProjectRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = ProjectStore(db_path)

    def save(self, *, name: str, path: str) -> ProjectWorkspace:
        return self._store.save(name=name, path=path)

    def get_current(self) -> ProjectWorkspace | None:
        return self._store.get_current()

    def get_by_id(self, project_id: str) -> ProjectWorkspace | None:
        return self._store.get_by_id(project_id)

    def list_projects(self) -> tuple[ProjectWorkspace, ...]:
        return self._store.list_projects()

    def select(self, name: str) -> ProjectWorkspace | None:
        return self._store.select(name)
