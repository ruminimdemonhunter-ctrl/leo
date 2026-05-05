from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from core.shared.constants import PLAN_GRAPH_SCHEMA_VERSION
from core.shared.types import JSONDict
from intelligence.planning.plan_step import PlanStep, PlanStepStatus


@dataclass(frozen=True, slots=True)
class PlanGraph:
    plan_id: str
    goal_type: str
    created_at: datetime
    steps: tuple[PlanStep, ...]
    schema_version: str = PLAN_GRAPH_SCHEMA_VERSION
    metadata: JSONDict = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        plan_id: str,
        goal_type: str,
        steps: tuple[PlanStep, ...],
        metadata: JSONDict | None = None,
    ) -> "PlanGraph":
        return cls(
            plan_id=plan_id,
            goal_type=goal_type,
            created_at=datetime.now(UTC),
            steps=steps,
            metadata=metadata or {},
        )

    def ordered_steps(self) -> tuple[PlanStep, ...]:
        return self.steps

    def step_by_id(self, step_id: str) -> PlanStep | None:
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None

    def ready_steps(self) -> tuple[PlanStep, ...]:
        step_statuses = {step.step_id: step.status for step in self.steps}
        ready: list[PlanStep] = []

        for step in self.steps:
            if step.status not in {PlanStepStatus.PENDING, PlanStepStatus.READY}:
                continue

            if all(step_statuses.get(dep) == PlanStepStatus.COMPLETED for dep in step.dependencies):
                ready.append(replace(step, status=PlanStepStatus.READY))

        return tuple(ready)

    def update_step(self, updated_step: PlanStep) -> "PlanGraph":
        updated_steps = tuple(
            updated_step if step.step_id == updated_step.step_id else step
            for step in self.steps
        )
        return replace(self, steps=updated_steps)

    def execution_state(self) -> dict[str, int]:
        summary = {status.value: 0 for status in PlanStepStatus}
        for step in self.steps:
            summary[step.status.value] += 1
        return summary

    def to_dict(self) -> JSONDict:
        return {
            "plan_id": self.plan_id,
            "goal_type": self.goal_type,
            "created_at": self.created_at.isoformat(),
            "steps": [step.to_dict() for step in self.steps],
            "schema_version": self.schema_version,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "PlanGraph":
        return cls(
            plan_id=str(data["plan_id"]),
            goal_type=str(data["goal_type"]),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            steps=tuple(PlanStep.from_dict(step) for step in data.get("steps", [])),
            schema_version=str(data.get("schema_version", PLAN_GRAPH_SCHEMA_VERSION)),
            metadata=dict(data.get("metadata", {})),
        )
