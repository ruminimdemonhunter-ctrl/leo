from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from uuid import uuid4

from core.shared.constants import EXECUTION_RESULT_SCHEMA_VERSION
from core.shared.types import JSONDict


class VerificationStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    execution_id: str
    action_id: str
    success: bool
    timestamp: datetime
    execution_time_ms: int
    output: JSONDict
    error: str | None
    verification_status: VerificationStatus
    metadata: JSONDict
    schema_version: str = EXECUTION_RESULT_SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        action_id: str,
        success: bool,
        execution_time_ms: int,
        output: JSONDict | None = None,
        error: str | None = None,
        verification_status: VerificationStatus = VerificationStatus.UNKNOWN,
        metadata: JSONDict | None = None,
    ) -> "ExecutionResult":
        return cls(
            execution_id=str(uuid4()),
            action_id=action_id,
            success=success,
            timestamp=datetime.now(UTC),
            execution_time_ms=execution_time_ms,
            output=output or {},
            error=error,
            verification_status=verification_status,
            metadata=metadata or {},
        )

    def to_dict(self) -> JSONDict:
        return {
            "execution_id": self.execution_id,
            "action_id": self.action_id,
            "success": self.success,
            "timestamp": self.timestamp.isoformat(),
            "execution_time_ms": self.execution_time_ms,
            "output": self.output,
            "error": self.error,
            "verification_status": self.verification_status.value,
            "metadata": self.metadata,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, data: JSONDict) -> "ExecutionResult":
        return cls(
            execution_id=str(data["execution_id"]),
            action_id=str(data["action_id"]),
            success=bool(data["success"]),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            execution_time_ms=int(data["execution_time_ms"]),
            output=dict(data.get("output", {})),
            error=str(data["error"]) if data.get("error") is not None else None,
            verification_status=VerificationStatus(str(data["verification_status"])),
            metadata=dict(data.get("metadata", {})),
            schema_version=str(data.get("schema_version", EXECUTION_RESULT_SCHEMA_VERSION)),
        )
