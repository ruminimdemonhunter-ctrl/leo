from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import Enum


class HealthStatus(str, Enum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class SubsystemHealth:
    name: str
    status: HealthStatus
    updated_at: datetime
    last_heartbeat_at: datetime | None = None
    error: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)

    @classmethod
    def create(cls, name: str, metadata: dict[str, object] | None = None) -> "SubsystemHealth":
        return cls(
            name=name,
            status=HealthStatus.UNKNOWN,
            updated_at=datetime.now(UTC),
            metadata=dict(metadata or {}),
        )

    def with_status(self, status: HealthStatus, *, error: str | None = None) -> "SubsystemHealth":
        return replace(self, status=status, error=error, updated_at=datetime.now(UTC))

    def heartbeat(self) -> "SubsystemHealth":
        now = datetime.now(UTC)
        return replace(self, last_heartbeat_at=now, updated_at=now)


@dataclass(frozen=True, slots=True)
class HealthSnapshot:
    status: HealthStatus
    timestamp: datetime
    subsystems: tuple[SubsystemHealth, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "timestamp": self.timestamp.isoformat(),
            "subsystems": [
                {
                    "name": subsystem.name,
                    "status": subsystem.status.value,
                    "updated_at": subsystem.updated_at.isoformat(),
                    "last_heartbeat_at": (
                        subsystem.last_heartbeat_at.isoformat() if subsystem.last_heartbeat_at else None
                    ),
                    "error": subsystem.error,
                    "metadata": subsystem.metadata,
                }
                for subsystem in self.subsystems
            ],
        }


class HealthMonitor:
    """Tracks runtime subsystem health without changing subsystem behavior."""

    def __init__(self) -> None:
        self._subsystems: dict[str, SubsystemHealth] = {}

    def register_subsystem(self, name: str, *, metadata: dict[str, object] | None = None) -> SubsystemHealth:
        if name not in self._subsystems:
            self._subsystems[name] = SubsystemHealth.create(name, metadata)
        return self._subsystems[name]

    def mark_healthy(self, name: str) -> SubsystemHealth:
        return self._set_status(name, HealthStatus.HEALTHY)

    def mark_degraded(self, name: str, *, error: str | None = None) -> SubsystemHealth:
        return self._set_status(name, HealthStatus.DEGRADED, error=error)

    def mark_error(self, name: str, *, error: str | None = None) -> SubsystemHealth:
        return self._set_status(name, HealthStatus.ERROR, error=error)

    def heartbeat(self, name: str) -> SubsystemHealth:
        health = self._subsystems.get(name) or self.register_subsystem(name)
        updated = health.heartbeat()
        self._subsystems[name] = updated
        return updated

    def subsystem(self, name: str) -> SubsystemHealth | None:
        return self._subsystems.get(name)

    def snapshot(self) -> HealthSnapshot:
        subsystems = tuple(self._subsystems[name] for name in sorted(self._subsystems))
        status = _aggregate_status(subsystems)
        return HealthSnapshot(status=status, timestamp=datetime.now(UTC), subsystems=subsystems)

    def _set_status(self, name: str, status: HealthStatus, *, error: str | None = None) -> SubsystemHealth:
        health = self._subsystems.get(name) or self.register_subsystem(name)
        updated = health.with_status(status, error=error)
        self._subsystems[name] = updated
        return updated


def _aggregate_status(subsystems: tuple[SubsystemHealth, ...]) -> HealthStatus:
    if not subsystems:
        return HealthStatus.UNKNOWN
    if any(subsystem.status == HealthStatus.ERROR for subsystem in subsystems):
        return HealthStatus.ERROR
    if any(subsystem.status in {HealthStatus.DEGRADED, HealthStatus.UNKNOWN} for subsystem in subsystems):
        return HealthStatus.DEGRADED
    return HealthStatus.HEALTHY
