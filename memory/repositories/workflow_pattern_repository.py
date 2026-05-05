from __future__ import annotations

from pathlib import Path

from memory.core.workflow_pattern_memory import WorkflowPatternRecord
from memory.sqlite.workflow_pattern_store import WorkflowPatternStore


class WorkflowPatternRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = WorkflowPatternStore(db_path)

    def upsert(self, pattern: WorkflowPatternRecord) -> WorkflowPatternRecord:
        return self._store.upsert(pattern)

    def list_patterns(self, project_id: str | None = None) -> tuple[WorkflowPatternRecord, ...]:
        return self._store.list_patterns(project_id=project_id)

    def get(self, pattern_id: str) -> WorkflowPatternRecord | None:
        return self._store.get(pattern_id)

    def get_by_workflow_id(self, workflow_id: str) -> WorkflowPatternRecord | None:
        return self._store.get_by_workflow_id(workflow_id)

    def delete(self, pattern_id: str) -> bool:
        return self._store.delete(pattern_id)
