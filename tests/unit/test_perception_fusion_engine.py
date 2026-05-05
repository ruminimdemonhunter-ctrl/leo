from core.events import EventBus
from core.shared.enums import EventType
from perception.system_monitor.state_snapshot import StateSnapshot
from perception.voice.voice_context import VoiceContext
from perception.vision.perception_fusion_engine import PerceptionFusionEngine
from perception.vision.visual_context import VisualContext


def test_perception_fusion_emits_event() -> None:
    bus = EventBus()
    events = []
    bus.register(EventType.PERCEPTION_FUSED.value, events.append)

    engine = PerceptionFusionEngine(bus)
    fused = engine.fuse(
        visual_context=VisualContext.create(
            frame_id="f1",
            active_window_title="Window",
            visible_application="App",
        ),
        voice_context=VoiceContext.create(session_id="s1", transcript="hello", confidence=0.8),
        system_context=StateSnapshot.create(),
        semantic_context={"intent": "status"},
    )

    assert "visual_context" in fused
    assert "voice_context" in fused
    assert len(events) == 1
