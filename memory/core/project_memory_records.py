from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.project_memory_repository import ProjectMemoryRepository
    from memory.repositories.project_repository import ProjectRepository


_ALLOWED_PROJECT_MEMORY_TYPES = {"goal", "status", "note", "command", "important_file", "issue"}


@dataclass(frozen=True, slots=True)
class ProjectMemoryRecord:
    project_memory_id: str
    project_id: str
    memory_type: str
    title: str
    content: str
    tags: tuple[str, ...] = field(default_factory=tuple)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        project_id: str,
        memory_type: str,
        title: str,
        content: str,
        tags: list[str] | tuple[str, ...] | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
    ) -> "ProjectMemoryRecord":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or timestamp).astimezone(UTC)
        return cls(
            project_memory_id=str(uuid4()),
            project_id=validate_project_id(project_id),
            memory_type=validate_project_memory_type(memory_type),
            title=validate_project_memory_text(title, field_name="title"),
            content=validate_project_memory_text(content, field_name="content"),
            tags=normalize_project_memory_tags(tags),
            created_at=timestamp,
            updated_at=updated,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "project_memory_id": self.project_memory_id,
            "project_id": self.project_id,
            "memory_type": self.memory_type,
            "title": self.title,
            "content": self.content,
            "tags": list(self.tags),
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ProjectMemoryRecord":
        return cls(
            project_memory_id=str(data["project_memory_id"]),
            project_id=validate_project_id(str(data["project_id"])),
            memory_type=validate_project_memory_type(str(data["memory_type"])),
            title=validate_project_memory_text(str(data["title"]), field_name="title"),
            content=validate_project_memory_text(str(data["content"]), field_name="content"),
            tags=normalize_project_memory_tags(data.get("tags")),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
        )


class ProjectScopedMemory:
    def __init__(
        self,
        repository: "ProjectMemoryRepository",
        project_repository: "ProjectRepository",
    ) -> None:
        self._repository = repository
        self._project_repository = project_repository

    def add_project_memory(
        self,
        project_id: str,
        memory_type: str,
        title: str,
        content: str,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> ProjectMemoryRecord:
        normalized_project_id = validate_project_id(project_id)
        if self._project_repository.get_by_id(normalized_project_id) is None:
            raise ValueError("Project ID does not exist.")
        memory = ProjectMemoryRecord.create(
            project_id=normalized_project_id,
            memory_type=memory_type,
            title=title,
            content=content,
            tags=tags,
        )
        return self._repository.add(memory)

    def list_project_memories(
        self,
        project_id: str,
        memory_type: str | None = None,
    ) -> tuple[ProjectMemoryRecord, ...]:
        normalized_project_id = validate_project_id(project_id)
        if self._project_repository.get_by_id(normalized_project_id) is None:
            raise ValueError("Project ID does not exist.")
        normalized_type = validate_project_memory_type(memory_type) if memory_type is not None else None
        return self._repository.list_by_project(normalized_project_id, memory_type=normalized_type)

    def get_project_memory(self, project_memory_id: str) -> ProjectMemoryRecord | None:
        normalized_id = project_memory_id.strip()
        if not normalized_id:
            raise ValueError("Project memory ID is required.")
        return self._repository.get(normalized_id)

    def delete_project_memory(self, project_memory_id: str) -> bool:
        normalized_id = project_memory_id.strip()
        if not normalized_id:
            raise ValueError("Project memory ID is required.")
        return self._repository.delete(normalized_id)


def validate_project_memory_type(memory_type: str) -> str:
    normalized = memory_type.strip().lower()
    if normalized not in _ALLOWED_PROJECT_MEMORY_TYPES:
        raise ValueError(
            "Project memory type must be goal, status, note, command, important_file, or issue."
        )
    return normalized


def validate_project_id(project_id: str) -> str:
    normalized = project_id.strip()
    if not normalized:
        raise ValueError("Project ID is required.")
    return normalized


def validate_project_memory_text(value: str, *, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"Project memory {field_name} is required.")
    return normalized


def normalize_project_memory_tags(tags: object) -> tuple[str, ...]:
    if tags is None:
        return ()
    if not isinstance(tags, (list, tuple)):
        raise ValueError("Project memory tags must be a list.")
    normalized: list[str] = []
    for tag in tags:
        value = str(tag).strip()
        if value:
            normalized.append(value)
    return tuple(normalized)
