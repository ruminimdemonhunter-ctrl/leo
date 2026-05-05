from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.workflow_pattern_repository import WorkflowPatternRepository


@dataclass(frozen=True, slots=True)
class WorkflowPatternRecord:
    pattern_id: str
    workflow_id: str
    workflow_name: str
    associated_project_id: str | None
    usage_count: int
    success_count: int
    failure_count: int
    skipped_step_count: int
    last_used_at: datetime
    created_at: datetime
    updated_at: datetime

    @classmethod
    def create(
        cls,
        *,
        workflow_id: str,
        workflow_name: str,
        associated_project_id: str | None,
        usage_count: int = 1,
        success_count: int = 0,
        failure_count: int = 0,
        skipped_step_count: int = 0,
        last_used_at: datetime | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
    ) -> "WorkflowPatternRecord":
        workflow_id_value = validate_workflow_identifier(workflow_id, field_name="workflow ID")
        workflow_name_value = validate_workflow_identifier(workflow_name, field_name="workflow name")
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or timestamp).astimezone(UTC)
        last_used = (last_used_at or updated).astimezone(UTC)
        return cls(
            pattern_id=str(uuid4()),
            workflow_id=workflow_id_value,
            workflow_name=workflow_name_value,
            associated_project_id=normalize_optional_identifier(associated_project_id),
            usage_count=max(int(usage_count), 0),
            success_count=max(int(success_count), 0),
            failure_count=max(int(failure_count), 0),
            skipped_step_count=max(int(skipped_step_count), 0),
            last_used_at=last_used,
            created_at=timestamp,
            updated_at=updated,
        )

    def applied_result(
        self,
        *,
        workflow_name: str,
        associated_project_id: str | None,
        status: str,
        skipped_count: int,
    ) -> "WorkflowPatternRecord":
        now = datetime.now(UTC)
        normalized_status = validate_workflow_pattern_status(status)
        success_increment = 1 if normalized_status in {"completed", "completed_with_skips"} else 0
        failure_increment = 1 if normalized_status == "failed" else 0
        return replace(
            self,
            workflow_name=validate_workflow_identifier(workflow_name, field_name="workflow name"),
            associated_project_id=normalize_optional_identifier(associated_project_id),
            usage_count=self.usage_count + 1,
            success_count=self.success_count + success_increment,
            failure_count=self.failure_count + failure_increment,
            skipped_step_count=self.skipped_step_count + max(int(skipped_count), 0),
            last_used_at=now,
            updated_at=now,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "pattern_id": self.pattern_id,
            "workflow_id": self.workflow_id,
            "workflow_name": self.workflow_name,
            "associated_project_id": self.associated_project_id,
            "usage_count": self.usage_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "skipped_step_count": self.skipped_step_count,
            "last_used_at": serialize_utc_timestamp(self.last_used_at),
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "WorkflowPatternRecord":
        return cls(
            pattern_id=str(data["pattern_id"]),
            workflow_id=validate_workflow_identifier(str(data["workflow_id"]), field_name="workflow ID"),
            workflow_name=validate_workflow_identifier(str(data["workflow_name"]), field_name="workflow name"),
            associated_project_id=normalize_optional_identifier(data.get("associated_project_id")),
            usage_count=int(data["usage_count"]),
            success_count=int(data["success_count"]),
            failure_count=int(data["failure_count"]),
            skipped_step_count=int(data["skipped_step_count"]),
            last_used_at=parse_utc_timestamp(str(data["last_used_at"])),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
        )


class WorkflowPatternMemory:
    def __init__(self, repository: "WorkflowPatternRepository") -> None:
        self._repository = repository

    def record_workflow_result(
        self,
        workflow_id: str,
        workflow_name: str,
        project_id: str | None,
        status: str,
        skipped_count: int,
    ) -> WorkflowPatternRecord:
        normalized_workflow_id = validate_workflow_identifier(workflow_id, field_name="workflow ID")
        normalized_status = validate_workflow_pattern_status(status)
        existing = self._repository.get_by_workflow_id(normalized_workflow_id)
        if existing is None:
            success_count = 1 if normalized_status in {"completed", "completed_with_skips"} else 0
            failure_count = 1 if normalized_status == "failed" else 0
            created = WorkflowPatternRecord.create(
                workflow_id=normalized_workflow_id,
                workflow_name=workflow_name,
                associated_project_id=project_id,
                usage_count=1,
                success_count=success_count,
                failure_count=failure_count,
                skipped_step_count=max(int(skipped_count), 0),
            )
            return self._repository.upsert(created)
        updated = existing.applied_result(
            workflow_name=workflow_name,
            associated_project_id=project_id,
            status=normalized_status,
            skipped_count=skipped_count,
        )
        return self._repository.upsert(updated)

    def list_workflow_patterns(self, project_id: str | None = None) -> tuple[WorkflowPatternRecord, ...]:
        return self._repository.list_patterns(project_id=normalize_optional_identifier(project_id))

    def get_workflow_pattern(self, pattern_id: str) -> WorkflowPatternRecord | None:
        normalized = validate_workflow_identifier(pattern_id, field_name="pattern ID")
        return self._repository.get(normalized)

    def delete_workflow_pattern(self, pattern_id: str) -> bool:
        normalized = validate_workflow_identifier(pattern_id, field_name="pattern ID")
        return self._repository.delete(normalized)


def validate_workflow_identifier(value: str, *, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} is required.")
    return normalized


def normalize_optional_identifier(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def validate_workflow_pattern_status(status: str) -> str:
    normalized = status.strip().lower()
    if normalized not in {"completed", "completed_with_skips", "failed"}:
        raise ValueError("Workflow pattern status must be completed, completed_with_skips, or failed.")
    return normalized
