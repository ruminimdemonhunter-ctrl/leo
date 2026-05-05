from __future__ import annotations

from datetime import UTC, datetime

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict
from perception.system_monitor.state_snapshot import StateSnapshot
from perception.voice.voice_context import VoiceContext
from perception.vision.visual_context import VisualContext


class PerceptionFusionEngine:
    """Combines multimodal contexts into a unified, timestamped perception snapshot."""

    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus

    def fuse(
        self,
        *,
        visual_context: VisualContext | None,
        voice_context: VoiceContext | None,
        system_context: StateSnapshot | None,
        semantic_context: JSONDict | None,
    ) -> JSONDict:
        fused = {
            "timestamp": datetime.now(UTC).isoformat(),
            "visual_context": visual_context.to_dict() if visual_context else None,
            "voice_context": voice_context.to_dict() if voice_context else None,
            "system_context": system_context.to_dict() if system_context else None,
            "semantic_context": semantic_context or {},
            "alignment": {"mode": "placeholder", "aligned": True},
        }

        self._event_bus.dispatch(
            Event.create(
                source="perception.fusion_engine",
                event_type=EventType.PERCEPTION_FUSED.value,
                payload={"fused_context": fused},
            )
        )
        return fused
