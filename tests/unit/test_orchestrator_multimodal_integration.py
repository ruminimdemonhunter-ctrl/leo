from core.events import Event, EventBus
from core.orchestrator import Orchestrator
from core.shared.enums import EventType
from memory.core import MemoryManager
from perception.vision.screen_frame import ScreenFrame


def test_orchestrator_multimodal_integration(sandbox_tmp_path) -> None:
    bus = EventBus()
    memory = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "memory.db")
    orchestrator = Orchestrator(event_bus=bus, memory_manager=memory)

    frame = ScreenFrame.create(
        resolution="1920x1080",
        active_window="Dashboard - Browser",
        image_reference="data/frames/frame_1.png",
        metadata={"text_hint": "System status"},
    )

    bus.dispatch(
        Event.create(
            source="test",
            event_type=EventType.SCREEN_CAPTURED.value,
            payload={"frame": frame.to_dict()},
        )
    )
    bus.dispatch(
        Event.create(
            source="test",
            event_type=EventType.VOICE_TRANSCRIBED.value,
            payload={
                "voice_context": {
                    "session_id": "s1",
                    "timestamp": "2026-05-03T00:00:00+00:00",
                    "transcript": "check system status",
                    "confidence": 0.9,
                    "metadata": {},
                }
            },
        )
    )

    latest = orchestrator.get_latest_unified_perception_snapshot()
    assert latest is not None
    records = memory.recent_memory_records(limit=50)
    assert any(record.memory_type == "fused_perception_context" for record in records)
