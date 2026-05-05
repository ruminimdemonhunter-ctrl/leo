from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from core.shared.constants import MEMORY_RECORD_SCHEMA_VERSION
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    record_id: str
    memory_type: str
    source: str
    timestamp: datetime
    tags: tuple[str, ...]
    payload: JSONDict
    embedding_reference: str | None = None
    metadata: JSONDict = field(default_factory=dict)
    schema_version: str = MEMORY_RECORD_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        memory_type: str,
        source: str,
        payload: JSONDict,
        tags: tuple[str, ...] = (),
        embedding_reference: str | None = None,
        metadata: JSONDict | None = None,
    ) -> "MemoryRecord":
        return cls(
            record_id=str(uuid4()),
            memory_type=memory_type,
            source=source,
            timestamp=datetime.now(UTC),
            tags=tags,
            payload=payload,
            embedding_reference=embedding_reference,
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "record_id": self.record_id,
            "memory_type": self.memory_type,
            "source": self.source,
            "timestamp": self.timestamp.isoformat(),
            "tags": list(self.tags),
            "payload": self.payload,
            "embedding_reference": self.embedding_reference,
            "metadata": self.metadata,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "MemoryRecord":
        return cls(
            record_id=str(data["record_id"]),
            memory_type=str(data["memory_type"]),
            source=str(data["source"]),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            payload=dict(data.get("payload", {})),
            embedding_reference=(
                str(data["embedding_reference"])
                if data.get("embedding_reference") is not None
                else None
            ),
            metadata=dict(data.get("metadata", {})),
            schema_version=str(data.get("schema_version", MEMORY_RECORD_SCHEMA_VERSION)),
        )
