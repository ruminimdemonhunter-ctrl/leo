from __future__ import annotations

from core.events import EventBus
from perception.system_monitor.context_manager import ContextManager
from perception.system_monitor.process_monitor import ProcessMonitor
from perception.system_monitor.resource_monitor import ResourceMonitor
from perception.system_monitor.window_monitor import WindowMonitor


class SystemMonitor:
    """Coordinates monitor lifecycle and observation polling for system awareness."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        polling_intervals: dict[str, float] | None = None,
        enabled_monitors: dict[str, bool] | None = None,
        resource_monitor: ResourceMonitor | None = None,
        process_monitor: ProcessMonitor | None = None,
        window_monitor: WindowMonitor | None = None,
        context_manager: ContextManager | None = None,
    ) -> None:
        self._event_bus = event_bus
        intervals = polling_intervals or {}
        enabled = enabled_monitors or {}

        self.resource_monitor = resource_monitor or ResourceMonitor(
            event_bus,
            poll_interval_seconds=float(intervals.get("resource_interval_seconds", 1.0)),
            enabled=bool(enabled.get("resource_monitor", True)),
        )
        self.process_monitor = process_monitor or ProcessMonitor(
            event_bus,
            poll_interval_seconds=float(intervals.get("process_interval_seconds", 2.0)),
            enabled=bool(enabled.get("process_monitor", True)),
        )
        self.window_monitor = window_monitor or WindowMonitor(
            event_bus,
            poll_interval_seconds=float(intervals.get("window_interval_seconds", 1.0)),
            enabled=bool(enabled.get("window_monitor", True)),
        )
        self.context_manager = context_manager or ContextManager(event_bus)
        self._running = False

    def start(self) -> None:
        self._running = True
        self.resource_monitor.start()
        self.process_monitor.start()
        self.window_monitor.start()

    def stop(self) -> None:
        self._running = False
        self.resource_monitor.stop()
        self.process_monitor.stop()
        self.window_monitor.stop()

    def poll_once(self) -> None:
        if not self._running:
            return

        self.resource_monitor.poll_once()
        self.process_monitor.poll_once()
        self.window_monitor.poll_once()

    def polling_loop(self, *, cycles: int = 1) -> None:
        if not self._running:
            return

        for _ in range(cycles):
            if not self._running:
                break
            self.poll_once()
