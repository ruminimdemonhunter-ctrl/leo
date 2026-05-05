from __future__ import annotations

from dataclasses import dataclass

from core.shared.types import JSONDict
from perception.text.intent_models import Intent
from perception.text.safe_intent_boundary import classify_request


@dataclass(frozen=True, slots=True)
class GoalTemplate:
    goal_type: str
    required_context: tuple[str, ...]


class GoalMapper:
    """Maps parsed intent structures into deterministic goal contracts."""

    def __init__(self) -> None:
        self._mapping: dict[str, GoalTemplate] = {
            "application.launch": GoalTemplate(
                goal_type="application.launch.intent",
                required_context=("active_window", "running_processes"),
            ),
            "system.status": GoalTemplate(
                goal_type="system.status.summary",
                required_context=("resource_usage", "running_processes", "focused_application"),
            ),
            "system.performance": GoalTemplate(
                goal_type="system.performance.analysis",
                required_context=("resource_usage", "running_processes"),
            ),
            "file.search": GoalTemplate(
                goal_type="file.search.context",
                required_context=("focused_application",),
            ),
            "conversational.general": GoalTemplate(
                goal_type="conversation.response",
                required_context=(),
            ),
        }

    def map_intent(self, intent: Intent) -> JSONDict:
        boundary = classify_request(intent.raw_input)
        if boundary.is_action_request:
            return {
                "goal_type": "system.action_refused",
                "required_context": [],
                "constraints": {},
                "prompt": intent.raw_input,
                "boundary_category": boundary.category,
                "boundary_reason": boundary.reason,
                "boundary_confidence": boundary.confidence,
            }

        template = self._mapping.get(
            intent.intent_type,
            GoalTemplate(goal_type="conversation.response", required_context=()),
        )

        required_context = list(template.required_context)
        targets = {entity.normalized_value for entity in intent.entities if entity.entity_type == "system_target"}

        if intent.intent_type == "system.performance":
            if "disk" in targets and "disk_usage" not in required_context:
                required_context.append("disk_usage")
            if "battery" in targets and "battery_status" not in required_context:
                required_context.append("battery_status")
            if "network" in targets and "network_status" not in required_context:
                required_context.append("network_status")

        return {
            "goal_type": template.goal_type,
            "required_context": required_context,
            "constraints": {},
            "prompt": intent.raw_input,
        }
