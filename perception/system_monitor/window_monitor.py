from __future__ import annotations

import ctypes
import platform
import time
from ctypes import wintypes

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict

try:
    import psutil
except ImportError:  # pragma: no cover - environment dependent
    psutil = None  # type: ignore[assignment]


class WindowMonitor:
    """Observes active window and focused application with graceful platform fallback."""

    def __init__(self, event_bus: EventBus, *, poll_interval_seconds: float = 1.0, enabled: bool = True) -> None:
        self._event_bus = event_bus
        self._poll_interval_seconds = poll_interval_seconds
        self._enabled = enabled
        self._running = False
        self._last_window: str | None = None

    @property
    def enabled(self) -> bool:
        return self._enabled

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def collect(self) -> JSONDict:
        window_title, pid = self._get_active_window_title_and_pid()
        focused_application = self._get_process_name(pid)
        return {
            "active_window": window_title,
            "focused_application": focused_application,
        }

    def poll_once(self) -> JSONDict:
        if not self._enabled:
            return {}

        payload = self.collect()
        active_window = payload.get("active_window")

        if active_window != self._last_window:
            self._last_window = str(active_window) if active_window is not None else None
            event = Event.create(
                source="perception.window_monitor",
                event_type=EventType.WINDOW_FOCUS_CHANGED.value,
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

    def _get_active_window_title_and_pid(self) -> tuple[str | None, int | None]:
        if platform.system() != "Windows":
            return None, None

        try:
            user32 = ctypes.windll.user32
        except AttributeError:
            return None, None

        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None, None

        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return None, None

        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)

        process_id = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        return buffer.value or None, int(process_id.value)

    @staticmethod
    def _get_process_name(pid: int | None) -> str | None:
        if psutil is None or pid is None:
            return None

        try:
            return psutil.Process(pid).name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None
