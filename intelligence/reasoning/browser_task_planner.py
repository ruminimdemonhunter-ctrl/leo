from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from intelligence.reasoning.sensitive_action_policy import SensitiveActionPolicy, SensitiveActionPolicyResult

if TYPE_CHECKING:
    from memory.core.contact_memory import ContactMemoryRecord
    from memory.core.memory_manager import MemoryManager


@dataclass(frozen=True, slots=True)
class BrowserTaskStep:
    step_id: str
    action_type: str
    description: str
    requires_confirmation: bool
    sensitive: bool


@dataclass(frozen=True, slots=True)
class BrowserTaskPlan:
    browser_plan_id: str
    original_request: str
    interpreted_goal: str
    target_site: str | None
    required_user_inputs: tuple[str, ...]
    matched_contact: "ContactMemoryRecord | None"
    contact_lookup_summary: str | None
    steps: tuple[BrowserTaskStep, ...]
    policy_result: SensitiveActionPolicyResult
    risk_level: str
    warnings: tuple[str, ...]
    created_at: datetime


class BrowserTaskPlanner:
    """Builds safe browser task plans without opening or controlling a browser."""

    def __init__(self, *, policy: SensitiveActionPolicy, memory_manager: "MemoryManager") -> None:
        self._policy = policy
        self._memory_manager = memory_manager

    def create_plan(self, request: str) -> BrowserTaskPlan:
        normalized_request = " ".join(request.strip().split())
        lower_request = normalized_request.lower()
        policy_result = self._policy.check(normalized_request)
        target_site = _detect_target_site(lower_request)
        contact_query = _extract_contact_query(normalized_request, lower_request)
        matched_contact = None
        contact_lookup_summary: str | None = None
        required_user_inputs: list[str] = []
        warnings: list[str] = []
        steps: list[BrowserTaskStep] = []
        risk_level = "low"

        if any(token in lower_request for token in ("whatsapp", "message", "chat", "send")):
            interpreted_goal = "Prepare a safe browser-based messaging workflow without sending anything."
            target_site = target_site or "WhatsApp Web"
            if contact_query:
                matches = self._memory_manager.find_contact(contact_query)
                if matches:
                    matched_contact = matches[0]
                    contact_lookup_summary = _summarize_contact(matched_contact)
                else:
                    contact_lookup_summary = f"Unknown contact: {contact_query}. Add it with /contact add."
            if matched_contact is None:
                required_user_inputs.append("Recipient or contact name")
            steps.extend(
                (
                    _step("open_site", f"Open {target_site}.", requires_confirmation=False, sensitive=False),
                    _step("select_profile", "Select the correct browser profile or session if needed.", False, True),
                    _step("login_required", "Check whether login is required before continuing.", False, True),
                    _step("find_contact", "Find the intended contact or conversation.", False, True),
                    _step("draft_message", "Draft the message without sending it.", False, True),
                    _step("confirm_send", "Pause for explicit confirmation before any send action.", True, True),
                )
            )
            warnings.extend(
                (
                    "Private chats and messages are sensitive and should be reviewed carefully.",
                    "Passwords and secret keys must not be entered automatically.",
                    "Final message send always requires explicit confirmation.",
                )
            )
            if matched_contact is not None:
                warnings.append(f"Known contact: {matched_contact.display_name}")
            elif contact_query:
                warnings.append(f"Contact not found: {contact_query}. Suggestion: /contact add")
            risk_level = "high"
        elif any(token in lower_request for token in ("gmail", "email", "emails", "mail")):
            interpreted_goal = "Prepare a safe browser plan to inspect an email account."
            target_site = target_site or "Gmail"
            required_user_inputs.append("Account or mailbox identity")
            steps.extend(
                (
                    _step("open_site", f"Open {target_site}.", False, False),
                    _step("select_profile", "Select the correct account profile.", False, True),
                    _step("login_required", "Check whether login is required.", False, True),
                    _step("read_result", "Read matching email results without changing account state.", False, True),
                )
            )
            warnings.append("Email access may require login and involves private account data.")
            risk_level = "high"
        elif any(token in lower_request for token in ("youtube", "google", "search")):
            interpreted_goal = "Prepare a safe browser search workflow and read-only result review."
            target_site = target_site or ("YouTube" if "youtube" in lower_request else "Google")
            search_topic = _infer_search_topic(normalized_request, lower_request, target_site)
            if search_topic:
                required_user_inputs.append(f"Search topic: {search_topic}")
            steps.extend(
                (
                    _step("open_site", f"Open {target_site}.", False, False),
                    _step("search", "Run the intended search query.", False, False),
                    _step("read_result", "Review the relevant search results.", False, False),
                )
            )
            risk_level = "low"
        else:
            interpreted_goal = "Prepare a cautious generic browser navigation plan."
            steps.extend(
                (
                    _step("open_site", "Open the intended site or browser surface.", False, False),
                    _step("read_result", "Review the page state before any action.", False, False),
                )
            )
            warnings.append("The site or task is not specific yet, so additional user clarification may be needed.")
            risk_level = "moderate"

        return BrowserTaskPlan(
            browser_plan_id=str(uuid4()),
            original_request=normalized_request,
            interpreted_goal=interpreted_goal,
            target_site=target_site,
            required_user_inputs=tuple(dict.fromkeys(required_user_inputs)),
            matched_contact=matched_contact,
            contact_lookup_summary=contact_lookup_summary,
            steps=tuple(steps),
            policy_result=policy_result,
            risk_level=risk_level,
            warnings=_combine_policy_warnings(warnings, policy_result),
            created_at=datetime.now(UTC),
        )


def _step(
    action_type: str,
    description: str,
    requires_confirmation: bool,
    sensitive: bool,
) -> BrowserTaskStep:
    return BrowserTaskStep(
        step_id=str(uuid4()),
        action_type=action_type,
        description=description,
        requires_confirmation=requires_confirmation,
        sensitive=sensitive,
    )


def _detect_target_site(lower_request: str) -> str | None:
    if "whatsapp" in lower_request:
        return "WhatsApp Web"
    if "gmail" in lower_request:
        return "Gmail"
    if "youtube" in lower_request:
        return "YouTube"
    if "google" in lower_request:
        return "Google"
    if "browser" in lower_request:
        return "generic browser"
    return None


def _infer_search_topic(request: str, lower_request: str, target_site: str) -> str | None:
    if target_site.lower() == "youtube" and "search" in lower_request:
        marker = lower_request.split("search", 1)[1].strip()
        return marker or request
    if target_site.lower() == "google" and "search" in lower_request:
        marker = lower_request.split("search", 1)[1].strip()
        return marker or request
    return None


def _extract_contact_query(request: str, lower_request: str) -> str | None:
    for marker in ("to ", "for ", "message ", "chat with ", "open whatsapp for "):
        if marker in lower_request:
            index = lower_request.find(marker)
            raw = request[index + len(marker) :].strip()
            if raw:
                return raw
    return None


def _summarize_contact(record: "ContactMemoryRecord") -> str:
    parts = [record.display_name]
    if record.preferred_channel:
        parts.append(f"preferred channel: {record.preferred_channel}")
    if record.channel_hint:
        parts.append(f"hint: {record.channel_hint}")
    return " | ".join(parts)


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
