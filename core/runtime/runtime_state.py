from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import Enum

from core.shared.types import JSONDict


class RuntimeStatus(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


class SubsystemStatus(str, Enum):
    REGISTERED = "registered"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class SubsystemState:
    name: str
    status: SubsystemStatus
    registered_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    stopped_at: datetime | None = None
    error: str | None = None
    metadata: JSONDict = field(default_factory=dict)

    @classmethod
    def create(cls, name: str, metadata: JSONDict | None = None) -> "SubsystemState":
        now = datetime.now(UTC)
        return cls(
            name=name,
            status=SubsystemStatus.REGISTERED,
            registered_at=now,
            updated_at=now,
            metadata=metadata or {},
        )

    def with_status(
        self,
        status: SubsystemStatus,
        *,
        error: str | None = None,
    ) -> "SubsystemState":
        now = datetime.now(UTC)
        return replace(
            self,
            status=status,
            updated_at=now,
            started_at=now if status == SubsystemStatus.RUNNING else self.started_at,
            stopped_at=now if status == SubsystemStatus.STOPPED else self.stopped_at,
            error=error,
        )

    def to_dict(self) -> JSONDict:
        return {
            "name": self.name,
            "status": self.status.value,
            "registered_at": self.registered_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "stopped_at": self.stopped_at.isoformat() if self.stopped_at else None,
            "error": self.error,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "SubsystemState":
        started_at = data.get("started_at")
        stopped_at = data.get("stopped_at")
        return cls(
            name=str(data["name"]),
            status=SubsystemStatus(str(data["status"])),
            registered_at=datetime.fromisoformat(str(data["registered_at"])),
            updated_at=datetime.fromisoformat(str(data["updated_at"])),
            started_at=datetime.fromisoformat(str(started_at)) if started_at else None,
            stopped_at=datetime.fromisoformat(str(stopped_at)) if stopped_at else None,
            error=str(data["error"]) if data.get("error") is not None else None,
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True, slots=True)
class RuntimeState:
    status: RuntimeStatus
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    stopped_at: datetime | None = None
    error: str | None = None
    subsystems: tuple[SubsystemState, ...] = field(default_factory=tuple)

    @classmethod
    def create(cls) -> "RuntimeState":
        now = datetime.now(UTC)
        return cls(status=RuntimeStatus.STOPPED, created_at=now, updated_at=now)

    def with_status(self, status: RuntimeStatus, *, error: str | None = None) -> "RuntimeState":
        now = datetime.now(UTC)
        return replace(
            self,
            status=status,
            updated_at=now,
            started_at=now if status == RuntimeStatus.RUNNING else self.started_at,
            stopped_at=now if status == RuntimeStatus.STOPPED else self.stopped_at,
            error=error,
        )

    def with_subsystem(self, subsystem: SubsystemState) -> "RuntimeState":
        updated = {item.name: item for item in self.subsystems}
        updated[subsystem.name] = subsystem
        return replace(
            self,
            updated_at=datetime.now(UTC),
            subsystems=tuple(updated[name] for name in sorted(updated)),
        )

    def subsystem(self, name: str) -> SubsystemState | None:
        for subsystem in self.subsystems:
            if subsystem.name == name:
                return subsystem
        return None

    def to_dict(self) -> JSONDict:
        return {
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "stopped_at": self.stopped_at.isoformat() if self.stopped_at else None,
            "error": self.error,
            "subsystems": [subsystem.to_dict() for subsystem in self.subsystems],
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "RuntimeState":
        started_at = data.get("started_at")
        stopped_at = data.get("stopped_at")
        return cls(
            status=RuntimeStatus(str(data["status"])),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            updated_at=datetime.fromisoformat(str(data["updated_at"])),
            started_at=datetime.fromisoformat(str(started_at)) if started_at else None,
            stopped_at=datetime.fromisoformat(str(stopped_at)) if stopped_at else None,
            error=str(data["error"]) if data.get("error") is not None else None,
            subsystems=tuple(
                SubsystemState.from_dict(dict(item)) for item in data.get("subsystems", [])
            ),
        )
