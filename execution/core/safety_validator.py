from __future__ import annotations

from dataclasses import dataclass

from execution.core.action_request import ActionRequest, ActionRiskLevel
from execution.core.execution_policy import ExecutionPolicy


@dataclass(frozen=True, slots=True)
class SafetyValidation:
    allowed: bool
    risk_level: ActionRiskLevel
    requires_confirmation: bool
    blocked_reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "risk_level": self.risk_level.value,
            "requires_confirmation": self.requires_confirmation,
            "blocked_reason": self.blocked_reason,
        }


@dataclass(frozen=True, slots=True)
class SafetyRule:
    risk_level: ActionRiskLevel
    default_requires_confirmation: bool = False
    always_block: bool = False


class SafetyValidator:
    """Safety gate that combines static rules with configurable execution policies."""

    def __init__(self, policy: ExecutionPolicy) -> None:
        self._policy = policy
        self._rules = {
            "conversation.respond": SafetyRule(risk_level=ActionRiskLevel.SAFE),
            "system.action_refused": SafetyRule(risk_level=ActionRiskLevel.SAFE),
            "application.launch": SafetyRule(
                risk_level=ActionRiskLevel.WARNING,
                default_requires_confirmation=True,
            ),
            "process.inspect": SafetyRule(risk_level=ActionRiskLevel.SAFE),
            "filesystem.read": SafetyRule(risk_level=ActionRiskLevel.SAFE),
            "filesystem.list": SafetyRule(risk_level=ActionRiskLevel.SAFE),
            "filesystem.delete": SafetyRule(
                risk_level=ActionRiskLevel.CRITICAL,
                always_block=True,
            ),
            "shell.execute": SafetyRule(
                risk_level=ActionRiskLevel.DANGEROUS,
                always_block=True,
            ),
        }

    def validate(self, action: ActionRequest) -> SafetyValidation:
        rule = self._rules.get(action.action_type)
        if rule is None:
            return SafetyValidation(
                allowed=False,
                risk_level=ActionRiskLevel.CRITICAL,
                requires_confirmation=True,
                blocked_reason=f"Unknown action type: {action.action_type}",
            )

        effective_risk = max(action.risk_level, rule.risk_level, key=_risk_order)

        if rule.always_block:
            return SafetyValidation(
                allowed=False,
                risk_level=effective_risk,
                requires_confirmation=True,
                blocked_reason=f"Action category is blocked: {action.action_type}",
            )

        if not self._policy.allows(action_type=action.action_type, risk_level=effective_risk):
            return SafetyValidation(
                allowed=False,
                risk_level=effective_risk,
                requires_confirmation=True,
                blocked_reason="Action blocked by execution policy",
            )

        requires_confirmation = self._policy.requires_confirmation(
            action_type=action.action_type,
            risk_level=effective_risk,
            explicit_flag=action.requires_confirmation or rule.default_requires_confirmation,
        )

        return SafetyValidation(
            allowed=True,
            risk_level=effective_risk,
            requires_confirmation=requires_confirmation,
        )


def _risk_order(level: ActionRiskLevel) -> int:
    order = {
        ActionRiskLevel.SAFE: 0,
        ActionRiskLevel.WARNING: 1,
        ActionRiskLevel.DANGEROUS: 2,
        ActionRiskLevel.CRITICAL: 3,
    }
    return order[level]
