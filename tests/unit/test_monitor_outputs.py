from __future__ import annotations

from core.events import EventBus
from core.shared.enums import EventType
from perception.system_monitor.process_monitor import ProcessMonitor
from perception.system_monitor.resource_monitor import ResourceMonitor
from perception.system_monitor.window_monitor import WindowMonitor


class _Memory:
    def __init__(self, percent: float, rss: int = 0) -> None:
        self.percent = percent
        self.rss = rss


class _Proc:
    def __init__(self, *, pid: int, name: str, cpu_percent: float, rss: int) -> None:
        self.info = {
            "pid": pid,
            "name": name,
            "cpu_percent": cpu_percent,
            "memory_info": _Memory(percent=0, rss=rss),
        }


class _FakePsutil:
    NoSuchProcess = RuntimeError
    AccessDenied = PermissionError

    @staticmethod
    def cpu_percent(interval: float | None = None) -> float:
        return 11.0

    @staticmethod
    def virtual_memory() -> _Memory:
        return _Memory(percent=37.5)

    @staticmethod
    def disk_usage(path: str) -> _Memory:
        return _Memory(percent=67.2)

    @staticmethod
    def process_iter(attrs: list[str]):
        _ = attrs
        return [
            _Proc(pid=1, name="alpha", cpu_percent=20.0, rss=500),
            _Proc(pid=2, name="beta", cpu_percent=40.0, rss=100),
            _Proc(pid=3, name="gamma", cpu_percent=10.0, rss=900),
        ]


def test_resource_monitor_outputs_and_publishes_event(monkeypatch) -> None:
    from perception.system_monitor import resource_monitor as module

    monkeypatch.setattr(module, "psutil", _FakePsutil)

    bus = EventBus()
    events = []
    bus.register(EventType.RESOURCE_USAGE_UPDATED.value, events.append)

    monitor = ResourceMonitor(bus)
    payload = monitor.poll_once()

    assert payload["cpu_percent"] == 11.0
    assert payload["memory_percent"] == 37.5
    assert payload["disk_usage"] == 67.2
    assert len(events) == 1


def test_process_monitor_outputs_top_consumers(monkeypatch) -> None:
    from perception.system_monitor import process_monitor as module

    monkeypatch.setattr(module, "psutil", _FakePsutil)

    bus = EventBus()
    events = []
    bus.register(EventType.PROCESS_LIST_UPDATED.value, events.append)

    monitor = ProcessMonitor(bus, top_n=2)
    payload = monitor.poll_once()

    assert len(payload["running_processes"]) == 3
    assert payload["top_memory_consumers"][0]["name"] == "gamma"
    assert payload["top_cpu_consumers"][0]["name"] == "beta"
    assert len(events) == 1


def test_window_monitor_publishes_focus_changed_event() -> None:
    bus = EventBus()
    events = []
    bus.register(EventType.WINDOW_FOCUS_CHANGED.value, events.append)

    monitor = WindowMonitor(bus)
    monitor._get_active_window_title_and_pid = lambda: ("Editor", 123)  # type: ignore[method-assign]
    monitor._get_process_name = lambda pid: "code.exe"  # type: ignore[method-assign]

    payload = monitor.poll_once()

    assert payload["active_window"] == "Editor"
    assert payload["focused_application"] == "code.exe"
    assert len(events) == 1
