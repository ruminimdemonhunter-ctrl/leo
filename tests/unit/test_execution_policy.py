from execution.core.action_request import ActionRiskLevel
from execution.core.execution_policy import ExecutionPolicy


def test_execution_policy_blocks_configured_actions() -> None:
    policy = ExecutionPolicy(
        {
            "blocked_action_categories": ["shell.execute"],
            "safety_thresholds": {"max_allowed_risk": "critical"},
        }
    )

    assert not policy.allows(action_type="shell.execute", risk_level=ActionRiskLevel.SAFE)


def test_execution_policy_enforces_max_risk_threshold() -> None:
    policy = ExecutionPolicy({"safety_thresholds": {"max_allowed_risk": "safe"}})

    assert policy.allows(action_type="process.inspect", risk_level=ActionRiskLevel.SAFE)
    assert not policy.allows(action_type="application.launch", risk_level=ActionRiskLevel.WARNING)
