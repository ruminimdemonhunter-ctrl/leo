from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from execution.core.execution_result import ExecutionResult, VerificationStatus


class VerificationEngine:
    """Deterministic post-execution verification for auditable outcomes."""

    def verify(self, result: ExecutionResult) -> ExecutionResult:
        status = self._status_for(result)
        metadata = dict(result.metadata)
        metadata["verified_at"] = datetime.now(UTC).isoformat()
        metadata["verification_reason"] = self._reason_for(status)

        return replace(
            result,
            verification_status=status,
            metadata=metadata,
        )

    @staticmethod
    def _status_for(result: ExecutionResult) -> VerificationStatus:
        if result.metadata.get("blocked"):
            return VerificationStatus.BLOCKED
        if result.success and result.error is None:
            return VerificationStatus.PASSED
        if not result.success:
            return VerificationStatus.FAILED
        return VerificationStatus.UNKNOWN

    @staticmethod
    def _reason_for(status: VerificationStatus) -> str:
        reasons = {
            VerificationStatus.PASSED: "Execution completed without errors",
            VerificationStatus.FAILED: "Execution failed or returned an error",
            VerificationStatus.BLOCKED: "Execution blocked by safety/policy gate",
            VerificationStatus.UNKNOWN: "Execution outcome requires further inspection",
        }
        return reasons[status]
