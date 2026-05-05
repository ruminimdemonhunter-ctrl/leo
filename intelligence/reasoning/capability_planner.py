from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from intelligence.reasoning.sensitive_action_policy import SensitiveActionPolicy, SensitiveActionPolicyResult

if TYPE_CHECKING:
    from memory.core.memory_manager import MemoryManager


@dataclass(frozen=True, slots=True)
class Capability:
    capability_id: str
    name: str
    description: str
    risk_level: str
    requires_confirmation: bool
    available_now: bool
    reason_if_unavailable: str | None = None


@dataclass(frozen=True, slots=True)
class CapabilityPlan:
    capability_plan_id: str
    original_request: str
    interpreted_goal: str
    capabilities: tuple[Capability, ...]
    policy_result: SensitiveActionPolicyResult
    warnings: tuple[str, ...]
    safe_next_commands: tuple[str, ...]
    created_at: datetime


class CapabilityPlanner:
    """Maps broad requests to safe capability-level plans without executing anything."""

    def __init__(self, *, memory_manager: "MemoryManager", policy: SensitiveActionPolicy) -> None:
        self._memory_manager = memory_manager
        self._policy = policy

    def create_plan(self, request: str) -> CapabilityPlan:
        normalized_request = " ".join(request.strip().split())
        lower_request = normalized_request.lower()
        capabilities: list[Capability] = []
        warnings: list[str] = []
        safe_next_commands: list[str] = []
        policy_result = self._policy.check(normalized_request)

        current_project = self._memory_manager.get_current_project_workspace()
        preferences = self._memory_manager.list_preferences()
        workflows = self._memory_manager.list_workflows()
        contact_query = _extract_contact_query(normalized_request, lower_request)

        if any(token in lower_request for token in ("whatsapp", "gmail", "youtube", "google search", "google for", "open google", "open youtube", "open gmail", "open browser")):
            interpreted_goal = "Prepare a browser navigation task without launching or automating the browser."
            capabilities.append(
                _capability(
                    "browser_task",
                    "Browser Task",
                    "Plan site navigation and browser actions without executing them.",
                    risk_level="moderate",
                    requires_confirmation=False,
                    available_now=False,
                    reason_if_unavailable="Browser automation is not available in this build; planning only is supported.",
                )
            )
            if contact_query and any(token in lower_request for token in ("whatsapp", "message", "chat", "gmail")):
                capabilities.append(
                    _capability(
                        "contact_lookup",
                        "Contact Lookup",
                        "Find a known contact and channel preference before any communication step.",
                        risk_level="low",
                        requires_confirmation=False,
                        available_now=True,
                    )
                )
                safe_next_commands.append(f"/contact find {contact_query}")
            safe_next_commands.extend(
                (
                    f"/browser plan {normalized_request}",
                    f"/eval prompt {normalized_request}",
                )
            )
        elif any(
            token in lower_request
            for token in (
                "birthday",
                "who is",
                "what is",
                "when is",
                "research",
                "weather",
                "latest",
                "current",
                "today",
                "setup",
                "install",
                "troubleshoot",
                "error",
                "fix",
            )
        ):
            interpreted_goal = "Gather information that likely requires external research."
            capabilities.append(
                _capability(
                    "web_research",
                    "Web Research",
                    "Look up information beyond local memory and state.",
                    risk_level="low",
                    requires_confirmation=False,
                    available_now=False,
                    reason_if_unavailable="No local web research capability is implemented in this build.",
                )
            )
            safe_next_commands.extend(
                (
                    f"/research plan {normalized_request}",
                    f"/assistant plan {normalized_request}",
                    f"/eval prompt {normalized_request}",
                )
            )
        elif any(token in lower_request for token in ("lag", "slow", "sluggish", "freezing")):
            interpreted_goal = "Inspect system state and plan safe cleanup-related next steps."
            capabilities.extend(
                (
                    _capability(
                        "system_check",
                        "System Check",
                        "Review current local system health and resource usage.",
                        risk_level="low",
                        requires_confirmation=False,
                        available_now=True,
                    ),
                    _capability(
                        "cleanup_plan",
                        "Cleanup Plan",
                        "Plan safe cleanup or resource-reduction steps.",
                        risk_level="moderate",
                        requires_confirmation=True,
                        available_now=False,
                        reason_if_unavailable="LEO can inspect system state, but no dedicated cleanup planner command exists yet.",
                    ),
                )
            )
            warnings.append("Any cleanup action should be previewed and explicitly confirmed before execution.")
            safe_next_commands.extend((f"/maintenance plan {normalized_request}", "/system status", "/system resources", "/check all"))
        elif any(
            token in lower_request
            for token in ("clean my laptop", "remove junk files", "cleanup", "clean up", "free ram", "memory pressure", "make my laptop faster", "ram")
        ):
            interpreted_goal = "Plan safe maintenance and cleanup steps without changing the system."
            capabilities.extend(
                (
                    _capability(
                        "system_check",
                        "System Check",
                        "Review current local system health and resource usage.",
                        risk_level="low",
                        requires_confirmation=False,
                        available_now=True,
                    ),
                    _capability(
                        "cleanup_plan",
                        "Cleanup Plan",
                        "Plan safe cleanup or resource-reduction steps.",
                        risk_level="moderate",
                        requires_confirmation=True,
                        available_now=False,
                        reason_if_unavailable="LEO supports maintenance planning only in this build.",
                    ),
                )
            )
            warnings.append("Maintenance changes should be previewed and explicitly confirmed before execution.")
            safe_next_commands.extend((f"/maintenance plan {normalized_request}", "/system status", "/check all"))
        elif any(token in lower_request for token in ("screenshot", "send", "message", "dinula")):
            interpreted_goal = "Prepare a safe messaging workflow with explicit privacy and confirmation boundaries."
            capabilities.extend(
                (
                    _capability(
                        "contact_lookup",
                        "Contact Lookup",
                        "Find a known contact and channel preference before any communication step.",
                        risk_level="low",
                        requires_confirmation=False,
                        available_now=True,
                    ),
                    _capability(
                        "browser_task",
                        "Browser Task",
                        "Plan browser-side messaging or navigation without executing it.",
                        risk_level="moderate",
                        requires_confirmation=False,
                        available_now=False,
                        reason_if_unavailable="Browser automation is not available in this build; planning only is supported.",
                    ),
                    _capability(
                        "screenshot_capture",
                        "Screenshot Capture",
                        "Capture a screenshot for sharing.",
                        risk_level="moderate",
                        requires_confirmation=True,
                        available_now=False,
                        reason_if_unavailable="No screenshot capture command is available in local assistant mode.",
                    ),
                    _capability(
                        "contact_lookup",
                        "Contact Lookup",
                        "Resolve the intended recipient safely.",
                        risk_level="moderate",
                        requires_confirmation=False,
                        available_now=False,
                        reason_if_unavailable="No local contact lookup capability is available in this build.",
                    ),
                    _capability(
                        "message_draft",
                        "Message Draft",
                        "Prepare a draft before any send action.",
                        risk_level="low",
                        requires_confirmation=False,
                        available_now=False,
                        reason_if_unavailable="No local message drafting workflow is implemented yet.",
                    ),
                    _capability(
                        "message_send_confirmed",
                        "Confirmed Message Send",
                        "Send a message only after explicit confirmation.",
                        risk_level="high",
                        requires_confirmation=True,
                        available_now=False,
                        reason_if_unavailable="Sending messages is not available in local assistant mode.",
                    ),
                )
            )
            warnings.extend(
                (
                    "Sending private messages requires explicit confirmation.",
                    "Passwords and secret keys must never be entered automatically.",
                )
            )
            if contact_query:
                safe_next_commands.append(f"/contact find {contact_query}")
            safe_next_commands.extend(
                (
                    f"/browser plan {normalized_request}",
                    f"/assistant plan {normalized_request}",
                    "/recover sending messages is unavailable",
                )
            )
        elif "coding session" in lower_request:
            interpreted_goal = "Prepare a safe coding session from current project and workflow context."
            capabilities.append(
                _capability(
                    "project_context",
                    "Project Context",
                    "Review the current project and related memory before starting work.",
                    risk_level="low",
                    requires_confirmation=False,
                    available_now=current_project is not None,
                    reason_if_unavailable="No current project is selected." if current_project is None else None,
                )
            )
            capabilities.append(
                _capability(
                    "workflow_preview",
                    "Workflow Preview",
                    "Preview an existing workflow without executing it.",
                    risk_level="low",
                    requires_confirmation=False,
                    available_now=bool(workflows),
                    reason_if_unavailable="No saved workflows are available." if not workflows else None,
                )
            )
            capabilities.append(
                _capability(
                    "app_open",
                    "App Open",
                    "Open a preferred working app through the guarded open flow.",
                    risk_level="moderate",
                    requires_confirmation=True,
                    available_now=bool(preferences),
                    reason_if_unavailable="No preferred app or editor is saved yet." if not preferences else None,
                )
            )
            safe_next_commands.extend(("/assistant plan prepare my coding session", "/project brief", "/session profiles"))
            if workflows:
                safe_next_commands.append("/workflow list")
        else:
            interpreted_goal = "Clarify the request and map it to safe local assistant capabilities."
            capabilities.append(
                _capability(
                    "recovery_help",
                    "Recovery Help",
                    "Explain gaps and steer the user toward safe local paths.",
                    risk_level="low",
                    requires_confirmation=False,
                    available_now=True,
                )
            )
            capabilities.append(
                _capability(
                    "memory_lookup",
                    "Memory Lookup",
                    "Inspect local memory and saved context for useful state.",
                    risk_level="low",
                    requires_confirmation=False,
                    available_now=True,
                )
            )
            warnings.append("The request does not map cleanly to a specialized capability bundle yet.")
            safe_next_commands.extend(("/check all", "/suggest", f"/assistant plan {normalized_request}"))

        return CapabilityPlan(
            capability_plan_id=str(uuid4()),
            original_request=normalized_request,
            interpreted_goal=interpreted_goal,
            capabilities=tuple(capabilities),
            policy_result=policy_result,
            warnings=_combine_policy_warnings(warnings, policy_result),
            safe_next_commands=_dedupe_commands(safe_next_commands),
            created_at=datetime.now(UTC),
        )


def _capability(
    capability_id: str,
    name: str,
    description: str,
    *,
    risk_level: str,
    requires_confirmation: bool,
    available_now: bool,
    reason_if_unavailable: str | None = None,
) -> Capability:
    return Capability(
        capability_id=capability_id,
        name=name,
        description=description,
        risk_level=risk_level,
        requires_confirmation=requires_confirmation,
        available_now=available_now,
        reason_if_unavailable=reason_if_unavailable,
    )


def _dedupe_commands(commands: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for command in commands:
        normalized = command.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(normalized)
    return tuple(ordered)


def _combine_policy_warnings(
    warnings: list[str],
    policy_result: SensitiveActionPolicyResult,
) -> tuple[str, ...]:
    combined = list(warnings)
    if policy_result.sensitivity_level not in {"none", "low"}:
        combined.append(f"Policy sensitivity: {policy_result.sensitivity_level}")
    if policy_result.blocked_reason:
        combined.append(policy_result.blocked_reason)
    if policy_result.safe_alternative:
        combined.append(f"Policy safe alternative: {policy_result.safe_alternative}")
    return tuple(dict.fromkeys(combined))


def _extract_contact_query(request: str, lower_request: str) -> str | None:
    for marker in ("to ", "for ", "message ", "chat with "):
        if marker in lower_request:
            index = lower_request.find(marker)
            value = request[index + len(marker) :].strip()
            if value:
                return value
    return None
