from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict
from perception.system_monitor.state_snapshot import StateSnapshot


class ContextManager:
    """Aggregates monitor observations into the latest system context snapshot."""

    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus
        self._snapshot = StateSnapshot.create()

        self._event_bus.register(EventType.RESOURCE_USAGE_UPDATED.value, self._handle_resource_update)
        self._event_bus.register(EventType.PROCESS_LIST_UPDATED.value, self._handle_process_update)
        self._event_bus.register(EventType.WINDOW_FOCUS_CHANGED.value, self._handle_window_update)

    def get_snapshot(self) -> StateSnapshot:
        return self._snapshot

    def _handle_resource_update(self, event: Event) -> None:
        self._snapshot = replace(
            self._snapshot,
            timestamp=datetime.now(UTC),
            cpu_percent=_to_float(event.payload.get("cpu_percent")),
            memory_percent=_to_float(event.payload.get("memory_percent")),
            disk_usage=_to_float(event.payload.get("disk_usage")),
        )
        self._publish_context_updated(tags=("resource",))

    def _handle_process_update(self, event: Event) -> None:
        processes = event.payload.get("running_processes", [])
        self._snapshot = replace(
            self._snapshot,
            timestamp=datetime.now(UTC),
            running_processes=tuple(dict(process) for process in processes if isinstance(process, dict)),
        )
        self._publish_context_updated(tags=("process",))

    def _handle_window_update(self, event: Event) -> None:
        self._snapshot = replace(
            self._snapshot,
            timestamp=datetime.now(UTC),
            active_window=_to_optional_str(event.payload.get("active_window")),
            focused_application=_to_optional_str(event.payload.get("focused_application")),
        )
        self._publish_context_updated(tags=("window",))

    def _publish_context_updated(self, *, tags: tuple[str, ...]) -> None:
        payload: JSONDict = {"snapshot": self._snapshot.to_dict()}
        event = Event.create(
            source="perception.context_manager",
            event_type=EventType.SYSTEM_CONTEXT_UPDATED.value,
            payload=payload,
            tags=tags,
        )
        self._event_bus.dispatch(event)


def _to_float(value: object) -> float | None:
    return float(value) if value is not None else None


def _to_optional_str(value: object) -> str | None:
    if value is None:
        return None
    return str(value)
