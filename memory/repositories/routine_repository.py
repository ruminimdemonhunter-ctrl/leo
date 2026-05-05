from __future__ import annotations

from pathlib import Path

from memory.core.routine_memory import RoutineRecord
from memory.sqlite.routine_store import RoutineStore


class RoutineRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = RoutineStore(db_path)

    def create(self, routine: RoutineRecord) -> RoutineRecord:
        return self._store.create(routine)

    def list_routines(self) -> tuple[RoutineRecord, ...]:
        return self._store.list_routines()

    def get(self, routine_id: str) -> RoutineRecord | None:
        return self._store.get(routine_id)

    def delete(self, routine_id: str) -> bool:
        return self._store.delete(routine_id)
