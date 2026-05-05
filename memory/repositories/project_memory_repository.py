from __future__ import annotations

from pathlib import Path

from memory.core.project_memory_records import ProjectMemoryRecord
from memory.sqlite.project_memory_store import ProjectMemoryStore


class ProjectMemoryRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = ProjectMemoryStore(db_path)

    def add(self, memory: ProjectMemoryRecord) -> ProjectMemoryRecord:
        return self._store.add(memory)

    def list_by_project(self, project_id: str, *, memory_type: str | None = None) -> tuple[ProjectMemoryRecord, ...]:
        return self._store.list_by_project(project_id, memory_type=memory_type)

    def get(self, project_memory_id: str) -> ProjectMemoryRecord | None:
        return self._store.get(project_memory_id)

    def delete(self, project_memory_id: str) -> bool:
        return self._store.delete(project_memory_id)
