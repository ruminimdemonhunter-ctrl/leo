"""Shared architecture primitives for reusable models, enums, and contracts."""

from core.shared.assistant_identity import AssistantIdentity, AssistantIdentityLoader, DEFAULT_SAFE_SYSTEM_PROMPT
from core.shared.models import Event, ExecutionState, Task, TaskStatus

__all__ = [
    "AssistantIdentity",
    "AssistantIdentityLoader",
    "DEFAULT_SAFE_SYSTEM_PROMPT",
    "Event",
    "ExecutionState",
    "Task",
    "TaskStatus",
]
