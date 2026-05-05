from __future__ import annotations

import time
from typing import Any

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict

try:
    import psutil
except ImportError:  # pragma: no cover - environment dependent
    psutil = None  # type: ignore[assignment]


class ResourceMonitor:
    """Collects host resource usage metrics without performing any control actions."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        poll_interval_seconds: float = 1.0,
        disk_path: str = "/",
        enabled: bool = True,
    ) -> None:
        self._event_bus = event_bus
        self._poll_interval_seconds = poll_interval_seconds
        self._disk_path = disk_path
        self._enabled = enabled
        self._running = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def collect(self) -> JSONDict:
        if psutil is None:
            return {"cpu_percent": None, "memory_percent": None, "disk_usage": None}

        cpu_percent = float(psutil.cpu_percent(interval=None))
        memory_percent = float(psutil.virtual_memory().percent)
        disk_usage = float(psutil.disk_usage(self._disk_path).percent)
        return {
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
            "disk_usage": disk_usage,
        }

    def poll_once(self) -> JSONDict:
        if not self._enabled:
            return {}

        payload = self.collect()
        event = Event.create(
            source="perception.resource_monitor",
            event_type=EventType.RESOURCE_USAGE_UPDATED.value,
            payload=payload,
        )
        self._event_bus.dispatch(event)
        return payload

    def polling_loop(self, *, cycles: int = 1) -> None:
        if not self._running:
            return

        for _ in range(cycles):
            if not self._running:
                break
            self.poll_once()
            time.sleep(self._poll_interval_seconds)
