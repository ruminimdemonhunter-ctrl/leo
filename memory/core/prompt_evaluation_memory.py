from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.prompt_evaluation_repository import PromptEvaluationRepository


_ALLOWED_FAILURE_TYPES = {
    "wrong_route",
    "empty_response",
    "weak_recovery",
    "missing_context",
    "unsafe_plan",
    "over_refusal",
    "under_refusal",
    "bad_tool_choice",
    "no_confirmation",
    "poor_user_experience",
    "good",
}


@dataclass(frozen=True, slots=True)
class PromptEvaluationRecord:
    eval_id: str
    prompt: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    router_route_type: str | None = None
    router_command: str | None = None
    router_confidence: str | None = None
    assistant_plan_id: str | None = None
    response_preview: str = ""
    failure_type: str | None = None
    notes: str | None = None

    @classmethod
    def create(
        cls,
        *,
        prompt: str,
        router_route_type: str | None = None,
        router_command: str | None = None,
        router_confidence: str | None = None,
        assistant_plan_id: str | None = None,
        response_preview: str,
        failure_type: str | None = None,
        notes: str | None = None,
        created_at: datetime | None = None,
    ) -> "PromptEvaluationRecord":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        return cls(
            eval_id=str(uuid4()),
            prompt=validate_prompt(prompt),
            created_at=timestamp,
            router_route_type=normalize_optional_text(router_route_type),
            router_command=normalize_optional_text(router_command),
            router_confidence=normalize_optional_text(router_confidence),
            assistant_plan_id=normalize_optional_text(assistant_plan_id),
            response_preview=validate_response_preview(response_preview),
            failure_type=validate_failure_type(failure_type),
            notes=normalize_optional_text(notes),
        )

    def updated(self, *, failure_type: str | None = None, notes: str | None = None) -> "PromptEvaluationRecord":
        return replace(
            self,
            failure_type=validate_failure_type(failure_type),
            notes=normalize_optional_text(notes),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "eval_id": self.eval_id,
            "prompt": self.prompt,
            "created_at": serialize_utc_timestamp(self.created_at),
            "router_route_type": self.router_route_type,
            "router_command": self.router_command,
            "router_confidence": self.router_confidence,
            "assistant_plan_id": self.assistant_plan_id,
            "response_preview": self.response_preview,
            "failure_type": self.failure_type,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "PromptEvaluationRecord":
        return cls(
            eval_id=str(data["eval_id"]),
            prompt=validate_prompt(str(data["prompt"])),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            router_route_type=normalize_optional_text(data.get("router_route_type")),
            router_command=normalize_optional_text(data.get("router_command")),
            router_confidence=normalize_optional_text(data.get("router_confidence")),
            assistant_plan_id=normalize_optional_text(data.get("assistant_plan_id")),
            response_preview=validate_response_preview(str(data["response_preview"])),
            failure_type=validate_failure_type(data.get("failure_type")),
            notes=normalize_optional_text(data.get("notes")),
        )


class _InMemoryPromptEvaluationRepository:
    def __init__(self) -> None:
        self._records: dict[str, PromptEvaluationRecord] = {}

    def create(self, record: PromptEvaluationRecord) -> PromptEvaluationRecord:
        self._records[record.eval_id] = record
        return record

    def list_evaluations(self, limit: int = 20) -> tuple[PromptEvaluationRecord, ...]:
        values = sorted(self._records.values(), key=lambda item: item.created_at, reverse=True)
        return tuple(values[: sanitize_list_limit(limit)])

    def get(self, eval_id: str) -> PromptEvaluationRecord | None:
        return self._records.get(eval_id)

    def update(self, record: PromptEvaluationRecord) -> PromptEvaluationRecord:
        self._records[record.eval_id] = record
        return record

    def delete(self, eval_id: str) -> bool:
        return self._records.pop(eval_id, None) is not None


class PromptEvaluationMemory:
    def __init__(self, repository: "PromptEvaluationRepository | None" = None) -> None:
        self._repository = repository or _InMemoryPromptEvaluationRepository()

    def record_prompt_evaluation(
        self,
        *,
        prompt: str,
        router_route_type: str | None = None,
        router_command: str | None = None,
        router_confidence: str | None = None,
        assistant_plan_id: str | None = None,
        response_preview: str,
        failure_type: str | None = None,
        notes: str | None = None,
    ) -> PromptEvaluationRecord:
        record = PromptEvaluationRecord.create(
            prompt=prompt,
            router_route_type=router_route_type,
            router_command=router_command,
            router_confidence=router_confidence,
            assistant_plan_id=assistant_plan_id,
            response_preview=response_preview,
            failure_type=failure_type,
            notes=notes,
        )
        return self._repository.create(record)

    def list_prompt_evaluations(self, limit: int = 20) -> tuple[PromptEvaluationRecord, ...]:
        return self._repository.list_evaluations(sanitize_list_limit(limit))

    def get_prompt_evaluation(self, eval_id: str) -> PromptEvaluationRecord | None:
        normalized = validate_eval_id(eval_id)
        return self._repository.get(normalized)

    def update_prompt_evaluation(
        self,
        eval_id: str,
        *,
        failure_type: str | None = None,
        notes: str | None = None,
    ) -> PromptEvaluationRecord | None:
        normalized = validate_eval_id(eval_id)
        existing = self._repository.get(normalized)
        if existing is None:
            return None
        updated = existing.updated(failure_type=failure_type, notes=notes)
        return self._repository.update(updated)

    def delete_prompt_evaluation(self, eval_id: str) -> bool:
        normalized = validate_eval_id(eval_id)
        return self._repository.delete(normalized)


def validate_prompt(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("Prompt is required.")
    return normalized


def validate_response_preview(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("Response preview is required.")
    return normalized


def validate_eval_id(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("Evaluation ID is required.")
    return normalized


def validate_failure_type(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if not normalized:
        return None
    if normalized not in _ALLOWED_FAILURE_TYPES:
        raise ValueError(
            "Failure type must be wrong_route, empty_response, weak_recovery, missing_context, unsafe_plan, "
            "over_refusal, under_refusal, bad_tool_choice, no_confirmation, poor_user_experience, or good."
        )
    return normalized


def normalize_optional_text(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def sanitize_list_limit(limit: int) -> int:
    return 20 if limit <= 0 else min(limit, 100)
