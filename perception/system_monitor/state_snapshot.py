from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class StateSnapshot:
    timestamp: datetime
    cpu_percent: float | None = None
    memory_percent: float | None = None
    disk_usage: float | None = None
    active_window: str | None = None
    running_processes: tuple[JSONDict, ...] = field(default_factory=tuple)
    focused_application: str | None = None
    battery_status: JSONDict | None = None
    network_status: JSONDict | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def create(cls) -> "StateSnapshot":
        return cls(timestamp=datetime.now(UTC))

    def to_dict(self) -> JSONDict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "cpu_percent": self.cpu_percent,
            "memory_percent": self.memory_percent,
            "disk_usage": self.disk_usage,
            "active_window": self.active_window,
            "running_processes": [dict(process) for process in self.running_processes],
            "focused_application": self.focused_application,
            "battery_status": self.battery_status,
            "network_status": self.network_status,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "StateSnapshot":
        return cls(
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            cpu_percent=float(data["cpu_percent"]) if data.get("cpu_percent") is not None else None,
            memory_percent=float(data["memory_percent"]) if data.get("memory_percent") is not None else None,
            disk_usage=float(data["disk_usage"]) if data.get("disk_usage") is not None else None,
            active_window=str(data["active_window"]) if data.get("active_window") is not None else None,
            running_processes=tuple(dict(p) for p in data.get("running_processes", [])),
            focused_application=(
                str(data["focused_application"]) if data.get("focused_application") is not None else None
            ),
            battery_status=dict(data["battery_status"]) if data.get("battery_status") else None,
            network_status=dict(data["network_status"]) if data.get("network_status") else None,
            tags=tuple(str(tag) for tag in data.get("tags", [])),
        )
