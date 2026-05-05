from __future__ import annotations

from datetime import UTC, datetime

from perception.system_monitor.state_snapshot import StateSnapshot


def test_state_snapshot_serialization_roundtrip() -> None:
    snapshot = StateSnapshot(
        timestamp=datetime.now(UTC),
        cpu_percent=12.5,
        memory_percent=42.0,
        disk_usage=63.2,
        active_window="Terminal",
        running_processes=({"pid": 101, "name": "python"},),
        focused_application="python.exe",
        battery_status={"percent": 88},
        network_status={"status": "online"},
        tags=("resource", "window"),
    )

    restored = StateSnapshot.from_dict(snapshot.to_dict())

    assert restored == snapshot
