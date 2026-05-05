from execution.core.action_request import ActionRequest, ActionRiskLevel


def test_action_request_serialization_roundtrip() -> None:
    request = ActionRequest.create(
        action_type="process.inspect",
        target="system",
        parameters={"limit": 3},
        risk_level=ActionRiskLevel.SAFE,
        source_task_id="task-1",
        tags=("audit",),
    )

    restored = ActionRequest.from_dict(request.to_dict())

    assert restored == request
