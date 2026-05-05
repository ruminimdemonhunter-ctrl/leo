from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.project_repository import ProjectRepository


@dataclass(frozen=True, slots=True)
class ProjectWorkspace:
    id: str
    name: str
    path: str
    is_current: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def create(
        cls,
        *,
        name: str,
        path: str,
        is_current: bool = True,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
    ) -> "ProjectWorkspace":
        created = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or created).astimezone(UTC)
        return cls(
            id=str(uuid4()),
            name=name,
            path=path,
            is_current=is_current,
            created_at=created,
            updated_at=updated,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "path": self.path,
            "is_current": self.is_current,
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ProjectWorkspace":
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            path=str(data["path"]),
            is_current=bool(data["is_current"]),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
        )


class ProjectMemory:
    def __init__(self, repository: "ProjectRepository") -> None:
        self._repository = repository

    def save_project(self, name: str, path: str) -> ProjectWorkspace:
        return self._repository.save(name=name, path=path)

    def get_current_project(self) -> ProjectWorkspace | None:
        return self._repository.get_current()

    def list_projects(self) -> list[ProjectWorkspace]:
        return list(self._repository.list_projects())

    def select_project(self, name: str) -> ProjectWorkspace | None:
        return self._repository.select(name)
