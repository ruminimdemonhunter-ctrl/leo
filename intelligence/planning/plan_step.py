from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4

from core.shared.constants import PLAN_STEP_SCHEMA_VERSION
from core.shared.types import JSONDict


class PlanStepStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class PlanStep:
    step_id: str
    action_type: str
    target: str
    parameters: JSONDict
    dependencies: tuple[str, ...]
    status: PlanStepStatus
    retry_count: int
    verification_requirements: tuple[str, ...]
    tags: tuple[str, ...] = field(default_factory=tuple)
    schema_version: str = PLAN_STEP_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        action_type: str,
        target: str,
        parameters: JSONDict | None = None,
        dependencies: tuple[str, ...] = (),
        status: PlanStepStatus = PlanStepStatus.PENDING,
        retry_count: int = 0,
        verification_requirements: tuple[str, ...] = (),
        tags: tuple[str, ...] = (),
        step_id: str | None = None,
    ) -> "PlanStep":
        return cls(
            step_id=step_id or str(uuid4()),
            action_type=action_type,
            target=target,
            parameters=parameters or {},
            dependencies=dependencies,
            status=status,
            retry_count=retry_count,
            verification_requirements=verification_requirements,
            tags=tags,
        )

    def to_dict(self) -> JSONDict:
        return {
            "step_id": self.step_id,
            "action_type": self.action_type,
            "target": self.target,
            "parameters": self.parameters,
            "dependencies": list(self.dependencies),
            "status": self.status.value,
            "retry_count": self.retry_count,
            "verification_requirements": list(self.verification_requirements),
            "tags": list(self.tags),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "PlanStep":
        return cls(
            step_id=str(data["step_id"]),
            action_type=str(data["action_type"]),
            target=str(data["target"]),
            parameters=dict(data.get("parameters", {})),
            dependencies=tuple(str(dep) for dep in data.get("dependencies", [])),
            status=PlanStepStatus(str(data["status"])),
            retry_count=int(data.get("retry_count", 0)),
            verification_requirements=tuple(
                str(requirement) for requirement in data.get("verification_requirements", [])
            ),
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            schema_version=str(data.get("schema_version", PLAN_STEP_SCHEMA_VERSION)),
        )
