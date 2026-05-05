from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.workflow_repository import WorkflowRepository


@dataclass(frozen=True, slots=True)
class WorkflowStep:
    type: str
    parameters: dict[str, object]
    description: str

    def to_dict(self) -> dict[str, object]:
        return {
            "type": self.type,
            "parameters": dict(self.parameters),
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "WorkflowStep":
        return cls(
            type=str(data["type"]),
            parameters=dict(data.get("parameters", {})),
            description=str(data["description"]),
        )


@dataclass(frozen=True, slots=True)
class WorkflowRecord:
    workflow_id: str
    name: str
    description: str
    steps: tuple[WorkflowStep, ...]
    associated_project_id: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_used_at: datetime | None = None

    @classmethod
    def create(
        cls,
        *,
        name: str,
        description: str,
        steps: list[WorkflowStep] | tuple[WorkflowStep, ...],
        associated_project_id: str | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
        last_used_at: datetime | None = None,
    ) -> "WorkflowRecord":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or timestamp).astimezone(UTC)
        return cls(
            workflow_id=str(uuid4()),
            name=name,
            description=description,
            steps=tuple(steps),
            associated_project_id=associated_project_id,
            tags=tuple(tags or ()),
            created_at=timestamp,
            updated_at=updated,
            last_used_at=last_used_at.astimezone(UTC) if last_used_at else None,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "workflow_id": self.workflow_id,
            "name": self.name,
            "description": self.description,
            "steps": [step.to_dict() for step in self.steps],
            "associated_project_id": self.associated_project_id,
            "tags": list(self.tags),
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
            "last_used_at": serialize_utc_timestamp(self.last_used_at) if self.last_used_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "WorkflowRecord":
        steps_raw = data.get("steps", [])
        return cls(
            workflow_id=str(data["workflow_id"]),
            name=str(data["name"]),
            description=str(data.get("description", "")),
            steps=tuple(WorkflowStep.from_dict(step) for step in steps_raw if isinstance(step, dict)),
            associated_project_id=str(data["associated_project_id"]) if data.get("associated_project_id") is not None else None,
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
            last_used_at=parse_utc_timestamp(str(data["last_used_at"])) if data.get("last_used_at") else None,
        )


class _InMemoryWorkflowRepository:
    def __init__(self) -> None:
        self._workflows: dict[str, WorkflowRecord] = {}

    def create(self, workflow: WorkflowRecord) -> WorkflowRecord:
        self._workflows[workflow.workflow_id] = workflow
        return workflow

    def list_workflows(self) -> tuple[WorkflowRecord, ...]:
        return tuple(self._workflows.values())

    def get(self, workflow_id: str) -> WorkflowRecord | None:
        return self._workflows.get(workflow_id)

    def delete(self, workflow_id: str) -> bool:
        return self._workflows.pop(workflow_id, None) is not None

    def update(self, workflow_id: str, fields: dict[str, object]) -> WorkflowRecord | None:
        current = self._workflows.get(workflow_id)
        if current is None:
            return None
        updated = WorkflowRecord(
            workflow_id=current.workflow_id,
            name=str(fields.get("name", current.name)),
            description=str(fields.get("description", current.description)),
            steps=tuple(fields.get("steps", current.steps)),
            associated_project_id=fields.get("associated_project_id", current.associated_project_id),
            tags=tuple(fields.get("tags", current.tags)),
            created_at=current.created_at,
            updated_at=fields.get("updated_at", current.updated_at),
            last_used_at=fields.get("last_used_at", current.last_used_at),
        )
        self._workflows[workflow_id] = updated
        return updated


class WorkflowMemory:
    def __init__(self, repository: "WorkflowRepository | None" = None) -> None:
        self._repository = repository or _InMemoryWorkflowRepository()

    def create_workflow(
        self,
        *,
        name: str,
        description: str,
        steps: list[dict[str, object]] | list[WorkflowStep],
        associated_project_id: str | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> WorkflowRecord:
        normalized_steps = validate_workflow_steps(steps)
        workflow = WorkflowRecord.create(
            name=name,
            description=description,
            steps=normalized_steps,
            associated_project_id=associated_project_id,
            tags=tags,
        )
        return self._repository.create(workflow)

    def list_workflows(self) -> tuple[WorkflowRecord, ...]:
        return self._repository.list_workflows()

    def get_workflow(self, workflow_id: str) -> WorkflowRecord | None:
        return self._repository.get(workflow_id)

    def delete_workflow(self, workflow_id: str) -> bool:
        return self._repository.delete(workflow_id)

    def update_workflow(self, workflow_id: str, fields: dict[str, object]) -> WorkflowRecord | None:
        normalized_fields = dict(fields)
        if "steps" in normalized_fields:
            normalized_fields["steps"] = tuple(validate_workflow_steps(normalized_fields["steps"]))
        normalized_fields["updated_at"] = datetime.now(UTC)
        return self._repository.update(workflow_id, normalized_fields)

    def register_workflow(
        self,
        *,
        workflow_id: str,
        name: str,
        steps: tuple[str, ...],
        tags: tuple[str, ...] = (),
    ) -> WorkflowRecord:
        structured_steps = [
            WorkflowStep(type=str(step), parameters={}, description=str(step))
            for step in steps
        ]
        workflow = WorkflowRecord(
            workflow_id=workflow_id,
            name=name,
            description=name,
            steps=tuple(structured_steps),
            tags=tags,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        return self._repository.create(workflow)

    def record_execution(self, workflow_id: str, *, success: bool) -> WorkflowRecord:
        current = self._repository.get(workflow_id)
        if current is None:
            raise KeyError(workflow_id)
        description_suffix = "used successfully" if success else "used with failure"
        updated = self.update_workflow(
            workflow_id,
            {
                "description": current.description,
                "last_used_at": datetime.now(UTC),
            },
        )
        if updated is None:
            raise KeyError(workflow_id)
        return updated


def validate_workflow_steps(steps: object) -> list[WorkflowStep]:
    if not isinstance(steps, (list, tuple)) or not steps:
        raise ValueError("Workflow steps must be a non-empty list.")
    normalized_steps: list[WorkflowStep] = []
    for step in steps:
        if isinstance(step, WorkflowStep):
            normalized_steps.append(step)
            continue
        if not isinstance(step, dict):
            raise ValueError("Workflow steps must be structured objects.")
        required_keys = {"type", "parameters", "description"}
        if not required_keys.issubset(step):
            raise ValueError("Workflow steps require type, parameters, and description.")
        step_type = str(step["type"]).strip()
        description = str(step["description"]).strip()
        parameters = step["parameters"]
        if not step_type or not description or not isinstance(parameters, dict):
            raise ValueError("Workflow steps require type, parameters, and description.")
        normalized_steps.append(
            WorkflowStep(
                type=step_type,
                parameters=dict(parameters),
                description=description,
            )
        )
    return normalized_steps
