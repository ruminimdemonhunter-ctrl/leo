from execution.core.execution_result import ExecutionResult, VerificationStatus
from execution.core.verification_engine import VerificationEngine


def test_verification_engine_marks_passed() -> None:
    engine = VerificationEngine()
    result = ExecutionResult.create(action_id="a1", success=True, execution_time_ms=5)

    verified = engine.verify(result)

    assert verified.verification_status == VerificationStatus.PASSED
    assert "verified_at" in verified.metadata


def test_verification_engine_marks_blocked() -> None:
    engine = VerificationEngine()
    result = ExecutionResult.create(
        action_id="a2",
        success=False,
        execution_time_ms=0,
        error="blocked",
        metadata={"blocked": True},
    )

    verified = engine.verify(result)

    assert verified.verification_status == VerificationStatus.BLOCKED
