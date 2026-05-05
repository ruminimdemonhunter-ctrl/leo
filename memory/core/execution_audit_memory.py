from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.execution_audit_repository import ExecutionAuditRepository


@dataclass(frozen=True, slots=True)
class ExecutionAuditEvent:
    id: str
    session_id: str | None
    proposal_id: str | None
    event_type: str
    action_type: str | None
    target: str | None
    resolved_command: str | None
    risk_level: str | None
    requires_confirmation: bool | None
    confirmed: bool | None
    success: bool | None
    error: str | None
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        event_type: str,
        session_id: str | None = None,
        proposal_id: str | None = None,
        action_type: str | None = None,
        target: str | None = None,
        resolved_command: str | None = None,
        risk_level: str | None = None,
        requires_confirmation: bool | None = None,
        confirmed: bool | None = None,
        success: bool | None = None,
        error: str | None = None,
        created_at: datetime | None = None,
    ) -> "ExecutionAuditEvent":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        return cls(
            id=str(uuid4()),
            session_id=session_id,
            proposal_id=proposal_id,
            event_type=event_type,
            action_type=action_type,
            target=target,
            resolved_command=resolved_command,
            risk_level=risk_level,
            requires_confirmation=requires_confirmation,
            confirmed=confirmed,
            success=success,
            error=error,
            created_at=timestamp,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "proposal_id": self.proposal_id,
            "event_type": self.event_type,
            "action_type": self.action_type,
            "target": self.target,
            "resolved_command": self.resolved_command,
            "risk_level": self.risk_level,
            "requires_confirmation": self.requires_confirmation,
            "confirmed": self.confirmed,
            "success": self.success,
            "error": self.error,
            "created_at": serialize_utc_timestamp(self.created_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ExecutionAuditEvent":
        return cls(
            id=str(data["id"]),
            session_id=str(data["session_id"]) if data.get("session_id") is not None else None,
            proposal_id=str(data["proposal_id"]) if data.get("proposal_id") is not None else None,
            event_type=str(data["event_type"]),
            action_type=str(data["action_type"]) if data.get("action_type") is not None else None,
            target=str(data["target"]) if data.get("target") is not None else None,
            resolved_command=str(data["resolved_command"]) if data.get("resolved_command") is not None else None,
            risk_level=str(data["risk_level"]) if data.get("risk_level") is not None else None,
            requires_confirmation=(
                bool(data["requires_confirmation"]) if data.get("requires_confirmation") is not None else None
            ),
            confirmed=bool(data["confirmed"]) if data.get("confirmed") is not None else None,
            success=bool(data["success"]) if data.get("success") is not None else None,
            error=str(data["error"]) if data.get("error") is not None else None,
            created_at=parse_utc_timestamp(str(data["created_at"])),
        )


class ExecutionAuditMemory:
    """Thin service for durable execution audit logging."""

    def __init__(self, repository: ExecutionAuditRepository) -> None:
        self._repository = repository

    def record_event(self, event: ExecutionAuditEvent) -> None:
        self._repository.record_event(event)

    def get_recent_events(self, limit: int = 20) -> list[ExecutionAuditEvent]:
        return list(self._repository.get_recent_events(limit=limit))

    def get_events_by_session(self, session_id: str, limit: int = 20) -> list[ExecutionAuditEvent]:
        return list(self._repository.get_events_by_session(session_id, limit=limit))

    def get_last_event(self) -> ExecutionAuditEvent | None:
        return self._repository.get_last_event()
