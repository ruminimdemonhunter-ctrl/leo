from execution.core.execution_result import ExecutionResult, VerificationStatus


def test_execution_result_serialization_roundtrip() -> None:
    result = ExecutionResult.create(
        action_id="action-1",
        success=True,
        execution_time_ms=12,
        output={"ok": True},
        verification_status=VerificationStatus.PASSED,
        metadata={"trace": "a"},
    )

    restored = ExecutionResult.from_dict(result.to_dict())

    assert restored == result
