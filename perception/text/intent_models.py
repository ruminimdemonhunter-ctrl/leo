from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from uuid import uuid4

from core.shared.constants import INTENT_SCHEMA_VERSION
from core.shared.types import JSONDict


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True, slots=True)
class ExtractedEntity:
    entity_type: str
    value: str
    confidence: float
    start_index: int | None = None
    end_index: int | None = None
    normalized_value: str | None = None
    metadata: JSONDict = field(default_factory=dict)
    schema_version: str = INTENT_SCHEMA_VERSION

    def to_dict(self) -> JSONDict:
        return {
            "entity_type": self.entity_type,
            "value": self.value,
            "confidence": self.confidence,
            "start_index": self.start_index,
            "end_index": self.end_index,
            "normalized_value": self.normalized_value,
            "metadata": self.metadata,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "ExtractedEntity":
        return cls(
            entity_type=str(data["entity_type"]),
            value=str(data["value"]),
            confidence=float(data["confidence"]),
            start_index=int(data["start_index"]) if data.get("start_index") is not None else None,
            end_index=int(data["end_index"]) if data.get("end_index") is not None else None,
            normalized_value=str(data["normalized_value"]) if data.get("normalized_value") is not None else None,
            metadata=dict(data.get("metadata", {})),
            schema_version=str(data.get("schema_version", INTENT_SCHEMA_VERSION)),
        )


@dataclass(frozen=True, slots=True)
class Intent:
    intent_id: str
    intent_type: str
    confidence: float
    entities: tuple[ExtractedEntity, ...]
    raw_input: str
    normalized_input: str
    tags: tuple[str, ...] = field(default_factory=tuple)
    schema_version: str = INTENT_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        intent_type: str,
        confidence: float,
        entities: tuple[ExtractedEntity, ...],
        raw_input: str,
        normalized_input: str,
        tags: tuple[str, ...] = (),
    ) -> "Intent":
        return cls(
            intent_id=str(uuid4()),
            intent_type=intent_type,
            confidence=confidence,
            entities=entities,
            raw_input=raw_input,
            normalized_input=normalized_input,
            tags=tags,
        )

    def to_dict(self) -> JSONDict:
        return {
            "intent_id": self.intent_id,
            "intent_type": self.intent_type,
            "confidence": self.confidence,
            "entities": [entity.to_dict() for entity in self.entities],
            "raw_input": self.raw_input,
            "normalized_input": self.normalized_input,
            "tags": list(self.tags),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "Intent":
        entities = tuple(ExtractedEntity.from_dict(entity) for entity in data.get("entities", []))
        return cls(
            intent_id=str(data["intent_id"]),
            intent_type=str(data["intent_type"]),
            confidence=float(data["confidence"]),
            entities=entities,
            raw_input=str(data["raw_input"]),
            normalized_input=str(data["normalized_input"]),
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            schema_version=str(data.get("schema_version", INTENT_SCHEMA_VERSION)),
        )


@dataclass(frozen=True, slots=True)
class ParsedRequest:
    request_id: str
    received_at: datetime
    raw_input: str
    normalized_input: str
    intent: Intent
    goal: JSONDict
    confidence_level: ConfidenceLevel
    metadata: JSONDict = field(default_factory=dict)
    schema_version: str = INTENT_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        raw_input: str,
        normalized_input: str,
        intent: Intent,
        goal: JSONDict,
        confidence_level: ConfidenceLevel,
        metadata: JSONDict | None = None,
    ) -> "ParsedRequest":
        return cls(
            request_id=str(uuid4()),
            received_at=datetime.now(UTC),
            raw_input=raw_input,
            normalized_input=normalized_input,
            intent=intent,
            goal=goal,
            confidence_level=confidence_level,
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "request_id": self.request_id,
            "received_at": self.received_at.isoformat(),
            "raw_input": self.raw_input,
            "normalized_input": self.normalized_input,
            "intent": self.intent.to_dict(),
            "goal": self.goal,
            "confidence_level": self.confidence_level.value,
            "metadata": self.metadata,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "ParsedRequest":
        return cls(
            request_id=str(data["request_id"]),
            received_at=datetime.fromisoformat(str(data["received_at"])),
            raw_input=str(data["raw_input"]),
            normalized_input=str(data["normalized_input"]),
            intent=Intent.from_dict(dict(data["intent"])),
            goal=dict(data.get("goal", {})),
            confidence_level=ConfidenceLevel(str(data["confidence_level"])),
            metadata=dict(data.get("metadata", {})),
            schema_version=str(data.get("schema_version", INTENT_SCHEMA_VERSION)),
        )
