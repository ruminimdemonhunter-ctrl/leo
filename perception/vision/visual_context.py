from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class VisualContext:
    frame_id: str
    timestamp: datetime
    active_window_title: str | None
    visible_application: str | None
    visible_text_regions: tuple[JSONDict, ...] = field(default_factory=tuple)
    ui_elements: tuple[JSONDict, ...] = field(default_factory=tuple)
    metadata: JSONDict = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        frame_id: str,
        active_window_title: str | None,
        visible_application: str | None,
        visible_text_regions: tuple[JSONDict, ...] = (),
        ui_elements: tuple[JSONDict, ...] = (),
        metadata: JSONDict | None = None,
    ) -> "VisualContext":
        return cls(
            frame_id=frame_id,
            timestamp=datetime.now(UTC),
            active_window_title=active_window_title,
            visible_application=visible_application,
            visible_text_regions=visible_text_regions,
            ui_elements=ui_elements,
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "frame_id": self.frame_id,
            "timestamp": self.timestamp.isoformat(),
            "active_window_title": self.active_window_title,
            "visible_application": self.visible_application,
            "visible_text_regions": [dict(item) for item in self.visible_text_regions],
            "ui_elements": [dict(item) for item in self.ui_elements],
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "VisualContext":
        return cls(
            frame_id=str(data["frame_id"]),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            active_window_title=str(data["active_window_title"]) if data.get("active_window_title") is not None else None,
            visible_application=str(data["visible_application"]) if data.get("visible_application") is not None else None,
            visible_text_regions=tuple(dict(item) for item in data.get("visible_text_regions", [])),
            ui_elements=tuple(dict(item) for item in data.get("ui_elements", [])),
            metadata=dict(data.get("metadata", {})),
        )
