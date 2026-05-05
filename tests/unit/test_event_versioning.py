from datetime import UTC, datetime

from core.shared.constants import EVENT_SCHEMA_VERSION
from core.shared.enums import EventPriority
from core.shared.models import Event


def test_event_includes_versioning_fields() -> None:
    event = Event.create(
        source="core",
        event_type="system.startup",
        priority=EventPriority.HIGH,
        tags=["boot", "core"],
    )

    assert event.schema_version == EVENT_SCHEMA_VERSION
    assert event.correlation_id == event.event_id
    assert event.tags == ("boot", "core")


def test_event_from_dict_handles_legacy_payload() -> None:
    legacy_event = {
        "event_id": "evt-1",
        "timestamp": datetime.now(UTC).isoformat(),
        "source": "legacy",
        "event_type": "legacy.event",
        "payload": {"ok": True},
        "priority": 50,
    }

    restored = Event.from_dict(legacy_event)

    assert restored.schema_version == EVENT_SCHEMA_VERSION
    assert restored.correlation_id == "evt-1"
    assert restored.tags == ()
