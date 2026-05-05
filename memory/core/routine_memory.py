from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.routine_repository import RoutineRepository


_ALLOWED_ROUTINE_COMMAND_PREFIXES = (
    "/project brief",
    "/project recent",
    "/workspace plan",
    "/workflow preview",
    "/session profiles",
    "/suggest",
    "/check",
)


@dataclass(frozen=True, slots=True)
class RoutineStep:
    step_id: str
    command: str
    description: str
    requires_confirmation: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "step_id": self.step_id,
            "command": self.command,
            "description": self.description,
            "requires_confirmation": self.requires_confirmation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "RoutineStep":
        return cls(
            step_id=str(data["step_id"]),
            command=validate_routine_command(str(data["command"])),
            description=validate_routine_text(str(data["description"]), field_name="description"),
            requires_confirmation=bool(data["requires_confirmation"]),
        )


@dataclass(frozen=True, slots=True)
class RoutineRecord:
    routine_id: str
    name: str
    description: str
    steps: tuple[RoutineStep, ...]
    tags: tuple[str, ...] = field(default_factory=tuple)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        name: str,
        description: str,
        steps: list[RoutineStep] | tuple[RoutineStep, ...],
        tags: list[str] | tuple[str, ...] | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
    ) -> "RoutineRecord":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or timestamp).astimezone(UTC)
        return cls(
            routine_id=str(uuid4()),
            name=validate_routine_text(name, field_name="name"),
            description=validate_routine_text(description, field_name="description"),
            steps=tuple(steps),
            tags=normalize_routine_tags(tags),
            created_at=timestamp,
            updated_at=updated,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "routine_id": self.routine_id,
            "name": self.name,
            "description": self.description,
            "steps": [step.to_dict() for step in self.steps],
            "tags": list(self.tags),
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "RoutineRecord":
        steps_raw = data.get("steps", [])
        return cls(
            routine_id=str(data["routine_id"]),
            name=validate_routine_text(str(data["name"]), field_name="name"),
            description=validate_routine_text(str(data["description"]), field_name="description"),
            steps=tuple(RoutineStep.from_dict(step) for step in steps_raw if isinstance(step, dict)),
            tags=normalize_routine_tags(data.get("tags")),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
        )


class _InMemoryRoutineRepository:
    def __init__(self) -> None:
        self._routines: dict[str, RoutineRecord] = {}

    def create(self, routine: RoutineRecord) -> RoutineRecord:
        self._routines[routine.routine_id] = routine
        return routine

    def list_routines(self) -> tuple[RoutineRecord, ...]:
        return tuple(self._routines.values())

    def get(self, routine_id: str) -> RoutineRecord | None:
        return self._routines.get(routine_id)

    def delete(self, routine_id: str) -> bool:
        return self._routines.pop(routine_id, None) is not None


class RoutineMemory:
    def __init__(self, repository: "RoutineRepository | None" = None) -> None:
        self._repository = repository or _InMemoryRoutineRepository()

    def create_routine(
        self,
        *,
        name: str,
        description: str,
        steps: list[dict[str, object]] | list[RoutineStep],
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> RoutineRecord:
        normalized_steps = validate_routine_steps(steps)
        routine = RoutineRecord.create(
            name=name,
            description=description,
            steps=normalized_steps,
            tags=tags,
        )
        return self._repository.create(routine)

    def list_routines(self) -> tuple[RoutineRecord, ...]:
        return self._repository.list_routines()

    def get_routine(self, routine_id: str) -> RoutineRecord | None:
        return self._repository.get(routine_id)

    def delete_routine(self, routine_id: str) -> bool:
        return self._repository.delete(routine_id)


def validate_routine_steps(steps: object) -> list[RoutineStep]:
    if not isinstance(steps, (list, tuple)) or not steps:
        raise ValueError("Routine steps must be a non-empty list.")
    normalized_steps: list[RoutineStep] = []
    for step in steps:
        if isinstance(step, RoutineStep):
            normalized_steps.append(step)
            continue
        if not isinstance(step, dict):
            raise ValueError("Routine steps must be structured objects.")
        required_keys = {"command", "description", "requires_confirmation"}
        if not required_keys.issubset(step):
            raise ValueError("Routine steps require command, description, and requires_confirmation.")
        normalized_steps.append(
            RoutineStep(
                step_id=str(step.get("step_id") or uuid4()),
                command=validate_routine_command(str(step["command"])),
                description=validate_routine_text(str(step["description"]), field_name="description"),
                requires_confirmation=bool(step["requires_confirmation"]),
            )
        )
    return normalized_steps


def validate_routine_command(command: str) -> str:
    normalized = " ".join(command.strip().split())
    if not normalized:
        raise ValueError("Routine command is required.")
    if any(token in normalized for token in ("&&", "||", ";", "|", ">", "<", "`", "$(", "cmd ", "powershell", "bash")):
        raise ValueError("Routine command is not allowed.")
    if not any(normalized == prefix or normalized.startswith(prefix + " ") for prefix in _ALLOWED_ROUTINE_COMMAND_PREFIXES):
        raise ValueError("Routine command is not allowlisted.")
    return normalized


def validate_routine_text(value: str, *, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"Routine {field_name} is required.")
    return normalized


def normalize_routine_tags(tags: object) -> tuple[str, ...]:
    if tags is None:
        return ()
    if not isinstance(tags, (list, tuple)):
        raise ValueError("Routine tags must be a list.")
    normalized: list[str] = []
    for tag in tags:
        value = str(tag).strip()
        if value:
            normalized.append(value)
    return tuple(normalized)
