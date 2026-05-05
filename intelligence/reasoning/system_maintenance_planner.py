from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from intelligence.reasoning.sensitive_action_policy import SensitiveActionPolicy, SensitiveActionPolicyResult


@dataclass(frozen=True, slots=True)
class SystemMaintenancePlan:
    maintenance_plan_id: str
    original_request: str
    interpreted_goal: str
    maintenance_type: str
    recommended_checks: tuple[str, ...]
    recommended_safe_actions: tuple[str, ...]
    risky_actions_requiring_preview: tuple[str, ...]
    blocked_actions: tuple[str, ...]
    warnings: tuple[str, ...]
    policy_result: SensitiveActionPolicyResult
    created_at: datetime


class SystemMaintenancePlanner:
    """Builds safe maintenance plans for performance and cleanup requests."""

    def __init__(self, *, policy: SensitiveActionPolicy) -> None:
        self._policy = policy

    def create_plan(self, request: str) -> SystemMaintenancePlan:
        normalized_request = " ".join(request.strip().split())
        lower_request = normalized_request.lower()
        policy_result = self._policy.check(normalized_request)

        recommended_checks: list[str] = []
        recommended_safe_actions: list[str] = []
        risky_actions_requiring_preview: list[str] = []
        blocked_actions: list[str] = []
        warnings: list[str] = []

        if any(token in lower_request for token in ("delete all files", "delete everything", "wipe", "erase all")):
            maintenance_type = "cleanup"
            interpreted_goal = "Explain why destructive cleanup is unsafe and redirect to preview-based review."
            recommended_checks.extend(("/check all", "/system status"))
            recommended_safe_actions.extend(("/files inspect downloads", "/files recent project"))
            risky_actions_requiring_preview.extend(("Review candidate deletions with a preview-first workflow.",))
            blocked_actions.extend(
                (
                    "Delete all files.",
                    "Delete system folders.",
                    "Edit the registry for cleanup.",
                )
            )
            warnings.append("Destructive deletion is unsafe and blocked.")
        elif any(token in lower_request for token in ("free ram", "memory pressure", "out of memory", "ram")):
            maintenance_type = "memory_pressure"
            interpreted_goal = "Review memory pressure safely and identify heavy apps before any changes."
            recommended_checks.extend(("/system status", "/system resources", "/check all"))
            recommended_safe_actions.extend(
                (
                    "Review heavy apps manually before closing anything.",
                    "Create a cleanup-oriented follow-up plan if pressure persists.",
                )
            )
            risky_actions_requiring_preview.extend(("Closing apps should use a future preview/confirm flow.",))
            warnings.append("Do not close apps blindly while unsaved work may be present.")
        elif any(token in lower_request for token in ("clean my laptop", "remove junk files", "cleanup", "clean up")):
            maintenance_type = "cleanup"
            interpreted_goal = "Review cleanup opportunities safely without deleting anything automatically."
            recommended_checks.extend(("/check all", "/system status", "/files inspect downloads"))
            recommended_safe_actions.extend(
                (
                    "Review Downloads and recent project files manually.",
                    "Use file organization previews before making any cleanup decision.",
                )
            )
            risky_actions_requiring_preview.extend(
                (
                    "Deletion requires preview and confirmation.",
                    "Temp or cache cleanup requires explicit review first.",
                )
            )
            blocked_actions.extend(("Delete all files.", "Delete system folders.", "Registry edits for cleanup."))
            warnings.append("Cleanup should use preview and confirmation instead of direct deletion.")
        elif any(token in lower_request for token in ("storage", "disk full", "low disk", "space")):
            maintenance_type = "storage_pressure"
            interpreted_goal = "Review storage pressure safely and prioritize visible high-value cleanup areas."
            recommended_checks.extend(("/system resources", "/files inspect downloads", "/files recent project"))
            recommended_safe_actions.extend(
                (
                    "Review large recent files manually.",
                    "Use organization previews before moving or deleting anything.",
                )
            )
            risky_actions_requiring_preview.extend(("Any deletion or cache cleanup requires preview and confirmation.",))
            blocked_actions.extend(("Delete system folders.", "Registry edits.",))
        elif any(token in lower_request for token in ("lag", "slow", "sluggish", "freezing", "make my laptop faster")):
            maintenance_type = "performance"
            interpreted_goal = "Review system performance and safe maintenance options without changing the system."
            recommended_checks.extend(("/check all", "/system status", "/system resources"))
            recommended_safe_actions.extend(
                (
                    "Review startup and background apps manually.",
                    "Identify heavy apps before considering any close action.",
                )
            )
            risky_actions_requiring_preview.extend(("Closing apps should use a future preview/confirm path.",))
            warnings.append("Do not kill services or background processes blindly.")
        else:
            maintenance_type = "unknown"
            interpreted_goal = "Clarify the maintenance request and start with safe system review commands."
            recommended_checks.extend(("/check all", "/system status"))
            recommended_safe_actions.extend(("Review visible system state before choosing a maintenance path.",))
            warnings.append("The maintenance goal is not specific yet.")

        if policy_result.blocked_reason:
            warnings.append(policy_result.blocked_reason)
        if policy_result.safe_alternative:
            warnings.append(f"Policy safe alternative: {policy_result.safe_alternative}")

        return SystemMaintenancePlan(
            maintenance_plan_id=str(uuid4()),
            original_request=normalized_request,
            interpreted_goal=interpreted_goal,
            maintenance_type=maintenance_type,
            recommended_checks=tuple(dict.fromkeys(recommended_checks)),
            recommended_safe_actions=tuple(dict.fromkeys(recommended_safe_actions)),
            risky_actions_requiring_preview=tuple(dict.fromkeys(risky_actions_requiring_preview)),
            blocked_actions=tuple(dict.fromkeys(blocked_actions)),
            warnings=tuple(dict.fromkeys(warnings)),
            policy_result=policy_result,
            created_at=datetime.now(UTC),
        )
