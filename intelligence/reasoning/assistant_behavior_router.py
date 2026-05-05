from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AssistantBehaviorRoute:
    route_type: str
    command: str | None
    confidence: str
    reason: str


class AssistantBehaviorRouter:
    """Deterministic local router for mapping user text to safe built-in commands."""

    def route(self, text: str) -> AssistantBehaviorRoute:
        normalized = " ".join(text.strip().lower().split())
        if not normalized:
            return AssistantBehaviorRoute("conversation", None, "low", "Empty request.")

        if normalized in {"show my project status", "project status", "check project status", "show project status"}:
            return AssistantBehaviorRoute("project", "/check project", "high", "Explicit project status request.")
        if normalized in {"show memory", "memory overview", "show memory overview"}:
            return AssistantBehaviorRoute("memory", "/memory overview", "high", "Explicit memory overview request.")
        if normalized in {"show workflows", "list workflows", "workflow list"}:
            return AssistantBehaviorRoute("workflow", "/workflow list", "high", "Explicit workflow listing request.")
        if normalized in {"what should i do next", "what next", "suggest next step", "give me suggestions"}:
            return AssistantBehaviorRoute("suggestion", "/suggest", "high", "Explicit suggestion request.")
        if normalized in {"prepare coding session", "prepare a coding session", "help me prepare coding session"}:
            return AssistantBehaviorRoute("check", "/check all", "moderate", "Preparation request maps to safe manual checks.")
        if normalized in {"open notepad", "launch notepad", "start notepad"}:
            return AssistantBehaviorRoute("app", "/open notepad", "high", "Safe built-in app open request.")
        if normalized in {"open calculator", "launch calculator", "start calculator"}:
            return AssistantBehaviorRoute("app", "/open calculator", "high", "Safe built-in app open request.")
        return AssistantBehaviorRoute("conversation", None, "low", "No safe local route matched.")
