from __future__ import annotations

from execution.core.action_request import ActionRequest


REFUSAL_MESSAGE = (
    "LEO can understand that request, but OS actions are disabled in this build. "
    "I can only answer conversationally right now."
)


class RefusalAdapter:
    """Returns a safe local refusal for action requests that cross the current build boundary."""

    def execute(self, action: ActionRequest) -> dict[str, object]:
        if action.action_type != "system.action_refused":
            raise ValueError(f"Unsupported action type: {action.action_type}")
        return {
            "response": REFUSAL_MESSAGE,
            "provider": "local",
            "model": "safe-intent-boundary",
        }
