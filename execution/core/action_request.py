from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from uuid import uuid4

from core.shared.constants import ACTION_SCHEMA_VERSION
from core.shared.types import JSONDict


class ActionRiskLevel(str, Enum):
    SAFE = "safe"
    WARNING = "warning"
    DANGEROUS = "dangerous"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class ActionRequest:
    action_id: str
    action_type: str
    target: str
    parameters: JSONDict
    risk_level: ActionRiskLevel
    requires_confirmation: bool
    source_task_id: str | None
    created_at: datetime
    tags: tuple[str, ...] = field(default_factory=tuple)
    schema_version: str = ACTION_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        action_type: str,
        target: str,
        parameters: JSONDict | None = None,
        risk_level: ActionRiskLevel = ActionRiskLevel.SAFE,
        requires_confirmation: bool = False,
        source_task_id: str | None = None,
        tags: tuple[str, ...] = (),
    ) -> "ActionRequest":
        return cls(
            action_id=str(uuid4()),
            action_type=action_type,
            target=target,
            parameters=parameters or {},
            risk_level=risk_level,
            requires_confirmation=requires_confirmation,
            source_task_id=source_task_id,
            created_at=datetime.now(UTC),
            tags=tags,
        )

    def to_dict(self) -> JSONDict:
        return {
            "action_id": self.action_id,
            "action_type": self.action_type,
            "target": self.target,
            "parameters": self.parameters,
            "risk_level": self.risk_level.value,
            "requires_confirmation": self.requires_confirmation,
            "source_task_id": self.source_task_id,
            "created_at": self.created_at.isoformat(),
            "tags": list(self.tags),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "ActionRequest":
        return cls(
            action_id=str(data["action_id"]),
            action_type=str(data["action_type"]),
            target=str(data["target"]),
            parameters=dict(data.get("parameters", {})),
            risk_level=ActionRiskLevel(str(data["risk_level"])),
            requires_confirmation=bool(data.get("requires_confirmation", False)),
            source_task_id=(
                str(data["source_task_id"])
                if data.get("source_task_id") is not None
                else None
            ),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            schema_version=str(data.get("schema_version", ACTION_SCHEMA_VERSION)),
        )
