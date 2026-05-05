from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from core.shared.constants import AUDIO_FRAME_SCHEMA_VERSION
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class AudioFrame:
    frame_id: str
    session_id: str
    timestamp: datetime
    duration_ms: int
    sample_rate_hz: int
    channels: int
    audio_reference: str
    tags: tuple[str, ...] = field(default_factory=tuple)
    metadata: JSONDict = field(default_factory=dict)
    schema_version: str = AUDIO_FRAME_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        session_id: str,
        duration_ms: int,
        sample_rate_hz: int,
        channels: int,
        audio_reference: str,
        tags: tuple[str, ...] = (),
        metadata: JSONDict | None = None,
    ) -> "AudioFrame":
        return cls(
            frame_id=str(uuid4()),
            session_id=session_id,
            timestamp=datetime.now(UTC),
            duration_ms=duration_ms,
            sample_rate_hz=sample_rate_hz,
            channels=channels,
            audio_reference=audio_reference,
            tags=tags,
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "frame_id": self.frame_id,
            "session_id": self.session_id,
            "timestamp": self.timestamp.isoformat(),
            "duration_ms": self.duration_ms,
            "sample_rate_hz": self.sample_rate_hz,
            "channels": self.channels,
            "audio_reference": self.audio_reference,
            "tags": list(self.tags),
            "metadata": self.metadata,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "AudioFrame":
        return cls(
            frame_id=str(data["frame_id"]),
            session_id=str(data["session_id"]),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            duration_ms=int(data["duration_ms"]),
            sample_rate_hz=int(data["sample_rate_hz"]),
            channels=int(data["channels"]),
            audio_reference=str(data["audio_reference"]),
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            metadata=dict(data.get("metadata", {})),
            schema_version=str(data.get("schema_version", AUDIO_FRAME_SCHEMA_VERSION)),
        )
