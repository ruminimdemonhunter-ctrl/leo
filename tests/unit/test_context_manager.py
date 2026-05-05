from __future__ import annotations

from core.events import Event, EventBus
from core.shared.enums import EventType
from perception.system_monitor.context_manager import ContextManager


def test_context_manager_aggregates_monitor_events() -> None:
    bus = EventBus()
    manager = ContextManager(bus)

    bus.dispatch(
        Event.create(
            source="test",
            event_type=EventType.RESOURCE_USAGE_UPDATED.value,
            payload={"cpu_percent": 10.0, "memory_percent": 20.0, "disk_usage": 30.0},
        )
    )
    bus.dispatch(
        Event.create(
            source="test",
            event_type=EventType.PROCESS_LIST_UPDATED.value,
            payload={"running_processes": [{"pid": 1, "name": "python"}]},
        )
    )
    bus.dispatch(
        Event.create(
            source="test",
            event_type=EventType.WINDOW_FOCUS_CHANGED.value,
            payload={"active_window": "Terminal", "focused_application": "powershell.exe"},
        )
    )

    snapshot = manager.get_snapshot()

    assert snapshot.cpu_percent == 10.0
    assert snapshot.memory_percent == 20.0
    assert snapshot.disk_usage == 30.0
    assert snapshot.active_window == "Terminal"
    assert snapshot.focused_application == "powershell.exe"
    assert snapshot.running_processes == ({"pid": 1, "name": "python"},)


def test_context_manager_publishes_system_context_updated_events() -> None:
    bus = EventBus()
    ContextManager(bus)

    context_events = []
    bus.register(EventType.SYSTEM_CONTEXT_UPDATED.value, context_events.append)

    bus.dispatch(
        Event.create(
            source="test",
            event_type=EventType.RESOURCE_USAGE_UPDATED.value,
            payload={"cpu_percent": 5.0, "memory_percent": 10.0, "disk_usage": 15.0},
        )
    )

    assert len(context_events) == 1
    payload = context_events[0].payload
    assert "snapshot" in payload
    assert payload["snapshot"]["cpu_percent"] == 5.0
