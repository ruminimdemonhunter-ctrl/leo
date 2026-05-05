from execution.core.action_request import ActionRequest, ActionRiskLevel
from execution.core.execution_policy import ExecutionPolicy
from execution.core.safety_validator import SafetyValidator


def test_safety_validator_allows_safe_inspection_action() -> None:
    validator = SafetyValidator(ExecutionPolicy({"safety_thresholds": {"max_allowed_risk": "warning"}}))
    action = ActionRequest.create(
        action_type="process.inspect",
        target="system",
        risk_level=ActionRiskLevel.SAFE,
    )

    validation = validator.validate(action)

    assert validation.allowed
    assert validation.risk_level == ActionRiskLevel.SAFE


def test_safety_validator_blocks_delete_action() -> None:
    validator = SafetyValidator(ExecutionPolicy())
    action = ActionRequest.create(
        action_type="filesystem.delete",
        target="C:/tmp/a.txt",
        risk_level=ActionRiskLevel.CRITICAL,
    )

    validation = validator.validate(action)

    assert not validation.allowed
    assert validation.blocked_reason is not None
