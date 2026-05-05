from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from core.shared.constants import PLAN_CHECKPOINT_SCHEMA_VERSION
from core.shared.types import JSONDict


@dataclass(frozen=True, slots=True)
class PlanCheckpoint:
    """Durable point-in-time snapshot for resumable plan recovery."""

    checkpoint_id: str
    plan_id: str
    timestamp: datetime
    execution_snapshot: JSONDict
    verification_snapshot: JSONDict
    recovery_metadata: JSONDict = field(default_factory=dict)
    schema_version: str = PLAN_CHECKPOINT_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        plan_id: str,
        execution_snapshot: JSONDict,
        verification_snapshot: JSONDict | None = None,
        recovery_metadata: JSONDict | None = None,
        checkpoint_id: str | None = None,
    ) -> "PlanCheckpoint":
        return cls(
            checkpoint_id=checkpoint_id or str(uuid4()),
            plan_id=plan_id,
            timestamp=datetime.now(UTC),
            execution_snapshot=execution_snapshot,
            verification_snapshot=verification_snapshot or {},
            recovery_metadata=recovery_metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "checkpoint_id": self.checkpoint_id,
            "plan_id": self.plan_id,
            "timestamp": self.timestamp.isoformat(),
            "execution_snapshot": self.execution_snapshot,
            "verification_snapshot": self.verification_snapshot,
            "recovery_metadata": self.recovery_metadata,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "PlanCheckpoint":
        return cls(
            checkpoint_id=str(data["checkpoint_id"]),
            plan_id=str(data["plan_id"]),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            execution_snapshot=dict(data.get("execution_snapshot", {})),
            verification_snapshot=dict(data.get("verification_snapshot", {})),
            recovery_metadata=dict(data.get("recovery_metadata", {})),
            schema_version=str(data.get("schema_version", PLAN_CHECKPOINT_SCHEMA_VERSION)),
        )
