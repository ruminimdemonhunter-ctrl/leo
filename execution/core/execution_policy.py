from __future__ import annotations

from execution.core.action_request import ActionRiskLevel


_RISK_ORDER: dict[ActionRiskLevel, int] = {
    ActionRiskLevel.SAFE: 0,
    ActionRiskLevel.WARNING: 1,
    ActionRiskLevel.DANGEROUS: 2,
    ActionRiskLevel.CRITICAL: 3,
}


class ExecutionPolicy:
    """Deterministic policy gate for action allowance and confirmation checks."""

    def __init__(self, config: dict[str, object] | None = None) -> None:
        config = config or {}
        thresholds = dict(config.get("safety_thresholds", {}))

        max_allowed_raw = str(thresholds.get("max_allowed_risk", ActionRiskLevel.WARNING.value))
        self._max_allowed_risk = ActionRiskLevel(max_allowed_raw)

        blocked = config.get("blocked_action_categories", [])
        self._blocked_action_categories = tuple(str(item) for item in blocked)

        confirmation = config.get("confirmation_required", [])
        self._confirmation_required = tuple(str(item) for item in confirmation)

    def allows(self, *, action_type: str, risk_level: ActionRiskLevel) -> bool:
        if action_type in self._blocked_action_categories:
            return False

        return _RISK_ORDER[risk_level] <= _RISK_ORDER[self._max_allowed_risk]

    def requires_confirmation(
        self,
        *,
        action_type: str,
        risk_level: ActionRiskLevel,
        explicit_flag: bool,
    ) -> bool:
        if explicit_flag:
            return True
        if action_type in self._confirmation_required:
            return True
        return risk_level in {ActionRiskLevel.DANGEROUS, ActionRiskLevel.CRITICAL}

    def lookup(self, action_type: str) -> dict[str, object]:
        return {
            "action_type": action_type,
            "blocked": action_type in self._blocked_action_categories,
            "requires_confirmation": action_type in self._confirmation_required,
            "max_allowed_risk": self._max_allowed_risk.value,
        }
