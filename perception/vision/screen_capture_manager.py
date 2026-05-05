from __future__ import annotations

import platform
from pathlib import Path
from uuid import uuid4

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict
from perception.system_monitor.window_monitor import WindowMonitor
from perception.vision.screen_frame import ScreenFrame


class ScreenCaptureManager:
    """Captures screen/window metadata and frame references without storing raw image bytes in memory."""

    def __init__(self, event_bus: EventBus, *, reference_directory: str = "data/frames") -> None:
        self._event_bus = event_bus
        self._reference_directory = Path(reference_directory)
        self._reference_directory.mkdir(parents=True, exist_ok=True)
        self._window_monitor = WindowMonitor(event_bus)

    def capture(self) -> ScreenFrame:
        active_window, _pid = self._window_monitor._get_active_window_title_and_pid()  # noqa: SLF001
        resolution = self._resolution_string()
        image_reference = str(self._reference_directory / f"frame_{uuid4()}.png")

        frame = ScreenFrame.create(
            resolution=resolution,
            active_window=active_window,
            image_reference=image_reference,
            metadata={
                "platform": platform.system(),
                "capture_mode": "metadata_only",
            },
        )

        self._event_bus.dispatch(
            Event.create(
                source="perception.screen_capture_manager",
                event_type=EventType.SCREEN_CAPTURED.value,
                payload={"frame": frame.to_dict()},
            )
        )
        return frame

    @staticmethod
    def _resolution_string() -> str:
        try:
            import ctypes

            width = ctypes.windll.user32.GetSystemMetrics(0)
            height = ctypes.windll.user32.GetSystemMetrics(1)
            if width and height:
                return f"{width}x{height}"
        except Exception:
            pass
        return "unknown"
