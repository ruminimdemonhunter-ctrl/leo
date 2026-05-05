from __future__ import annotations

import time
from operator import itemgetter

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict

try:
    import psutil
except ImportError:  # pragma: no cover - environment dependent
    psutil = None  # type: ignore[assignment]


class ProcessMonitor:
    """Observes process metadata and usage; does not modify process state."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        poll_interval_seconds: float = 2.0,
        top_n: int = 5,
        enabled: bool = True,
    ) -> None:
        self._event_bus = event_bus
        self._poll_interval_seconds = poll_interval_seconds
        self._top_n = top_n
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
            return {
                "running_processes": [],
                "top_memory_consumers": [],
                "top_cpu_consumers": [],
            }

        processes: list[JSONDict] = []
        for process in psutil.process_iter(attrs=["pid", "name", "cpu_percent", "memory_info"]):
            try:
                info = process.info
                memory_info = info.get("memory_info")
                processes.append(
                    {
                        "pid": int(info.get("pid", 0)),
                        "name": str(info.get("name") or "unknown"),
                        "cpu_percent": float(info.get("cpu_percent") or 0.0),
                        "memory_rss": int(memory_info.rss) if memory_info is not None else 0,
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        top_memory = sorted(processes, key=itemgetter("memory_rss"), reverse=True)[: self._top_n]
        top_cpu = sorted(processes, key=itemgetter("cpu_percent"), reverse=True)[: self._top_n]

        return {
            "running_processes": processes,
            "top_memory_consumers": top_memory,
            "top_cpu_consumers": top_cpu,
        }

    def poll_once(self) -> JSONDict:
        if not self._enabled:
            return {}

        payload = self.collect()
        event = Event.create(
            source="perception.process_monitor",
            event_type=EventType.PROCESS_LIST_UPDATED.value,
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
