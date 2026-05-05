from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class PendingExecutionProposal:
    id: str
    action_type: str
    target: str
    resolved_command: str
    risk_level: str
    requires_confirmation: bool
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        action_type: str,
        target: str,
        resolved_command: str,
        risk_level: str = "low",
        requires_confirmation: bool = True,
    ) -> "PendingExecutionProposal":
        return cls(
            id=str(uuid4()),
            action_type=action_type,
            target=target,
            resolved_command=resolved_command,
            risk_level=risk_level,
            requires_confirmation=requires_confirmation,
            created_at=datetime.now(UTC),
        )
