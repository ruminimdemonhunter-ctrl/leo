from __future__ import annotations

from pathlib import Path

from memory.core.workflow_memory import WorkflowRecord
from memory.sqlite.workflow_store import WorkflowStore


class WorkflowRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = WorkflowStore(db_path)

    def create(self, workflow: WorkflowRecord) -> WorkflowRecord:
        return self._store.create(workflow)

    def list_workflows(self) -> tuple[WorkflowRecord, ...]:
        return self._store.list_workflows()

    def get(self, workflow_id: str) -> WorkflowRecord | None:
        return self._store.get(workflow_id)

    def delete(self, workflow_id: str) -> bool:
        return self._store.delete(workflow_id)

    def update(self, workflow_id: str, fields: dict[str, object]) -> WorkflowRecord | None:
        return self._store.update(workflow_id, fields)
