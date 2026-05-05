from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from core.shared.constants import SCREEN_FRAME_SCHEMA_VERSION
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class ScreenFrame:
    frame_id: str
    timestamp: datetime
    resolution: str
    active_window: str | None
    image_reference: str
    extracted_text: str
    detected_elements: tuple[JSONDict, ...]
    tags: tuple[str, ...]
    metadata: JSONDict
    schema_version: str = SCREEN_FRAME_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        resolution: str,
        image_reference: str,
        active_window: str | None = None,
        extracted_text: str = "",
        detected_elements: tuple[JSONDict, ...] = (),
        tags: tuple[str, ...] = (),
        metadata: JSONDict | None = None,
    ) -> "ScreenFrame":
        return cls(
            frame_id=str(uuid4()),
            timestamp=datetime.now(UTC),
            resolution=resolution,
            active_window=active_window,
            image_reference=image_reference,
            extracted_text=extracted_text,
            detected_elements=detected_elements,
            tags=tags,
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "frame_id": self.frame_id,
            "timestamp": self.timestamp.isoformat(),
            "resolution": self.resolution,
            "active_window": self.active_window,
            "image_reference": self.image_reference,
            "extracted_text": self.extracted_text,
            "detected_elements": [dict(item) for item in self.detected_elements],
            "tags": list(self.tags),
            "metadata": self.metadata,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "ScreenFrame":
        return cls(
            frame_id=str(data["frame_id"]),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            resolution=str(data["resolution"]),
            active_window=str(data["active_window"]) if data.get("active_window") is not None else None,
            image_reference=str(data["image_reference"]),
            extracted_text=str(data.get("extracted_text", "")),
            detected_elements=tuple(dict(item) for item in data.get("detected_elements", [])),
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            metadata=dict(data.get("metadata", {})),
            schema_version=str(data.get("schema_version", SCREEN_FRAME_SCHEMA_VERSION)),
        )
