from core.events import Event, EventBus
from core.orchestrator import Orchestrator
from core.shared.enums import EventType
from memory.core import MemoryManager


def test_orchestrator_persists_request_execution_and_context(sandbox_tmp_path) -> None:
    bus = EventBus()
    memory = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "memory.db")
    orchestrator = Orchestrator(event_bus=bus, memory_manager=memory)

    orchestrator.receive_event(
        Event.create(
            source="test",
            event_type=EventType.USER_REQUEST_RECEIVED.value,
            payload={"request": "my laptop is slow"},
        )
    )

    bus.dispatch(
        Event.create(
            source="test",
            event_type=EventType.SYSTEM_CONTEXT_UPDATED.value,
            payload={"snapshot": {"timestamp": "2026-05-03T00:00:00+00:00", "cpu_percent": 10.0, "memory_percent": 20.0, "disk_usage": 30.0, "active_window": "Terminal", "running_processes": [], "focused_application": "powershell.exe", "battery_status": None, "network_status": None, "tags": []}},
        )
    )

    assert len(orchestrator.get_parsed_requests()) == 1
    assert len(orchestrator.get_plans()) == 1
    assert len(orchestrator.get_reasoning_traces()) == 1
    assert len(orchestrator.get_execution_results()) >= 1
    records = memory.recent_memory_records(limit=30)
    assert len(records) >= 4
    assert any(record.memory_type == "reasoning_trace" for record in records)
    assert len(memory.context_snapshot_repository.recent(limit=5)) == 1
