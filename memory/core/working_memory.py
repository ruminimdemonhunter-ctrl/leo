from __future__ import annotations

from collections import deque

from core.shared.models import Task
from core.shared.types import JSONDict
from perception.system_monitor.state_snapshot import StateSnapshot


class WorkingMemory:
    """In-memory active cognition state for the current runtime session."""

    def __init__(self, *, max_recent_context: int = 20, max_temporary_entries: int = 100) -> None:
        self._active_tasks: dict[str, Task] = {}
        self._recent_context: deque[StateSnapshot] = deque(maxlen=max_recent_context)
        self._temporary: dict[str, JSONDict] = {}
        self._max_temporary_entries = max_temporary_entries

    def set_active_task(self, task: Task) -> None:
        self._active_tasks[task.task_id] = task

    def clear_active_task(self, task_id: str) -> None:
        self._active_tasks.pop(task_id, None)

    def get_active_task(self, task_id: str) -> Task | None:
        return self._active_tasks.get(task_id)

    def get_all_active_tasks(self) -> tuple[Task, ...]:
        return tuple(self._active_tasks.values())

    def add_context_snapshot(self, snapshot: StateSnapshot) -> None:
        self._recent_context.append(snapshot)

    def get_recent_context(self, limit: int = 5) -> tuple[StateSnapshot, ...]:
        if limit <= 0:
            return ()
        return tuple(list(self._recent_context)[-limit:])

    def put_temporary(self, key: str, value: JSONDict) -> None:
        if key not in self._temporary and len(self._temporary) >= self._max_temporary_entries:
            oldest_key = next(iter(self._temporary))
            self._temporary.pop(oldest_key, None)
        self._temporary[key] = value

    def get_temporary(self, key: str) -> JSONDict | None:
        return self._temporary.get(key)

    def cleanup_session(self) -> None:
        self._active_tasks.clear()
        self._recent_context.clear()
        self._temporary.clear()
