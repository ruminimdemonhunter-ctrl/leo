from __future__ import annotations

from pathlib import Path

from memory.core.prompt_evaluation_memory import PromptEvaluationRecord
from memory.sqlite.prompt_evaluation_store import PromptEvaluationStore


class PromptEvaluationRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = PromptEvaluationStore(db_path)

    def create(self, record: PromptEvaluationRecord) -> PromptEvaluationRecord:
        return self._store.create(record)

    def list_evaluations(self, limit: int = 20) -> tuple[PromptEvaluationRecord, ...]:
        return self._store.list_evaluations(limit=limit)

    def get(self, eval_id: str) -> PromptEvaluationRecord | None:
        return self._store.get(eval_id)

    def update(self, record: PromptEvaluationRecord) -> PromptEvaluationRecord:
        return self._store.update(record)

    def delete(self, eval_id: str) -> bool:
        return self._store.delete(eval_id)
