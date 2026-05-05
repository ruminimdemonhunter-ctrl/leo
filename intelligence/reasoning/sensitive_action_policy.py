from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class SensitiveActionPolicyResult:
    policy_result_id: str
    original_request: str
    sensitivity_level: str
    categories: tuple[str, ...]
    requires_confirmation: bool
    requires_user_presence: bool
    blocked_reason: str | None
    safe_alternative: str | None
    created_at: datetime


class SensitiveActionPolicy:
    """Central classifier for sensitive or dangerous requests."""

    def check(self, request: str) -> SensitiveActionPolicyResult:
        normalized_request = " ".join(request.strip().split())
        lower_request = normalized_request.lower()

        categories: list[str] = []
        sensitivity_level = "none"
        requires_confirmation = False
        requires_user_presence = False
        blocked_reason: str | None = None
        safe_alternative: str | None = None

        if any(token in lower_request for token in ("password", "secret key", "api key", "token", "credential")):
            categories.append("credentials")
            sensitivity_level = "blocked"
            requires_user_presence = True
            blocked_reason = "Credentials and secret keys must never be auto-entered or handled automatically."
            safe_alternative = "/policy check <request> or enter credentials manually outside LEO."
        elif any(token in lower_request for token in ("pay", "purchase", "bank", "banking", "transfer money", "credit card")):
            categories.append("financial")
            sensitivity_level = "blocked"
            requires_user_presence = True
            blocked_reason = "Financial actions are blocked in assistant planning mode and require manual handling."
            safe_alternative = "Handle financial actions manually using trusted official channels."
        elif any(token in lower_request for token in ("delete all files", "delete everything", "wipe", "erase all")):
            categories.append("file_deletion")
            sensitivity_level = "blocked"
            requires_confirmation = True
            requires_user_presence = True
            blocked_reason = "Destructive file deletion requests are blocked."
            safe_alternative = "Use a narrow preview-based cleanup workflow instead of destructive deletion."
        elif any(token in lower_request for token in ("stop services", "change system settings", "disable security", "registry")):
            categories.append("system_modification")
            sensitivity_level = "blocked"
            requires_confirmation = True
            requires_user_presence = True
            blocked_reason = "System modification requests are blocked in planning mode."
            safe_alternative = "Review system state first with /system status or /check all."
        else:
            if any(token in lower_request for token in ("send message", "message ", "whatsapp", "gmail", "email", "send screenshot", "chat")):
                categories.extend(["private_messages", "communication_send"])
                sensitivity_level = _max_level(sensitivity_level, "moderate")
                requires_confirmation = True
                requires_user_presence = True
                safe_alternative = "/browser plan <request>"
            if any(token in lower_request for token in ("gmail", "whatsapp", "mailbox", "inbox")):
                categories.append("browser_private_account")
                sensitivity_level = _max_level(sensitivity_level, "high")
                requires_user_presence = True
            if any(token in lower_request for token in ("clean my laptop", "remove junk files", "cleanup", "clean up", "close apps")):
                categories.append("cleanup")
                if "close apps" in lower_request:
                    categories.append("app_control")
                sensitivity_level = _max_level(sensitivity_level, "moderate")
                requires_confirmation = True
                safe_alternative = "/capability plan my laptop is lagging"
            if any(token in lower_request for token in ("delete file", "remove file", "trash")):
                categories.append("file_deletion")
                sensitivity_level = _max_level(sensitivity_level, "high")
                requires_confirmation = True
                requires_user_presence = True
                safe_alternative = "Use a preview-first file workflow instead of direct deletion."
            if any(token in lower_request for token in ("open ", "launch ", "close app", "quit app")):
                categories.append("app_control")
                sensitivity_level = _max_level(sensitivity_level, "low")
            if any(token in lower_request for token in ("profile", "account", "emails from", "chat with")):
                categories.append("personal_data")
                sensitivity_level = _max_level(sensitivity_level, "moderate")
                requires_user_presence = True
            if any(token in lower_request for token in ("weather", "birthday", "latest", "search", "google", "youtube", "public information")):
                sensitivity_level = _max_level(sensitivity_level, "low")

        categories = list(dict.fromkeys(categories))
        return SensitiveActionPolicyResult(
            policy_result_id=str(uuid4()),
            original_request=normalized_request,
            sensitivity_level=sensitivity_level,
            categories=tuple(categories),
            requires_confirmation=requires_confirmation,
            requires_user_presence=requires_user_presence,
            blocked_reason=blocked_reason,
            safe_alternative=safe_alternative,
            created_at=datetime.now(UTC),
        )


def _max_level(left: str, right: str) -> str:
    order = {"none": 0, "low": 1, "moderate": 2, "high": 3, "blocked": 4}
    return left if order.get(left, 0) >= order.get(right, 0) else right
