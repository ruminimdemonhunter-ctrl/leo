from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class VoiceContext:
    session_id: str
    timestamp: datetime
    transcript: str
    confidence: float
    metadata: JSONDict = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        session_id: str,
        transcript: str,
        confidence: float,
        metadata: JSONDict | None = None,
    ) -> "VoiceContext":
        return cls(
            session_id=session_id,
            timestamp=datetime.now(UTC),
            transcript=transcript,
            confidence=confidence,
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "session_id": self.session_id,
            "timestamp": self.timestamp.isoformat(),
            "transcript": self.transcript,
            "confidence": self.confidence,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "VoiceContext":
        return cls(
            session_id=str(data["session_id"]),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            transcript=str(data.get("transcript", "")),
            confidence=float(data.get("confidence", 0.0)),
            metadata=dict(data.get("metadata", {})),
        )
