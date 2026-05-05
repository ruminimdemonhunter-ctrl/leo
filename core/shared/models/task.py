from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from core.shared.constants import TASK_SCHEMA_VERSION
from core.shared.enums.priority_levels import PriorityLevel
from core.shared.enums.task_states import TaskStatus
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class Task:
    task_id: str
    created_at: datetime
    updated_at: datetime
    status: TaskStatus
    priority: PriorityLevel
    source: str
    goal: str
    context: JSONDict = field(default_factory=dict)
    metadata: JSONDict = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        source: str,
        goal: str,
        task_id: str | None = None,
        status: TaskStatus = TaskStatus.PENDING,
        priority: PriorityLevel = PriorityLevel.NORMAL,
        context: JSONDict | None = None,
        metadata: JSONDict | None = None,
    ) -> "Task":
        now = datetime.now(UTC)
        return cls(
            task_id=task_id or str(uuid4()),
            created_at=now,
            updated_at=now,
            status=status,
            priority=priority,
            source=source,
            goal=goal,
            context=context or {},
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "schema_version": TASK_SCHEMA_VERSION,
            "task_id": self.task_id,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "status": self.status.value,
            "priority": int(self.priority),
            "source": self.source,
            "goal": self.goal,
            "context": self.context,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "Task":
        return cls(
            task_id=str(data["task_id"]),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            updated_at=datetime.fromisoformat(str(data["updated_at"])),
            status=TaskStatus(str(data["status"])),
            priority=PriorityLevel(int(data["priority"])),
            source=str(data["source"]),
            goal=str(data["goal"]),
            context=dict(data.get("context", {})),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True, slots=True)
class ExecutionState:
    task_id: str
    state: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    attempt: int = 0
    last_error: str | None = None
    metadata: JSONDict = field(default_factory=dict)

    @classmethod
    def create(cls, *, task_id: str, state: str = "queued") -> "ExecutionState":
        return cls(task_id=task_id, state=state)

    def to_dict(self) -> JSONDict:
        return {
            "task_id": self.task_id,
            "state": self.state,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "attempt": self.attempt,
            "last_error": self.last_error,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "ExecutionState":
        started_at = data.get("started_at")
        finished_at = data.get("finished_at")
        return cls(
            task_id=str(data["task_id"]),
            state=str(data["state"]),
            started_at=datetime.fromisoformat(str(started_at)) if started_at else None,
            finished_at=datetime.fromisoformat(str(finished_at)) if finished_at else None,
            attempt=int(data.get("attempt", 0)),
            last_error=str(data["last_error"]) if data.get("last_error") is not None else None,
            metadata=dict(data.get("metadata", {})),
        )
