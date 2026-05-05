from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from memory.core.session_profile_memory import (
    SessionProfileApp,
    SessionProfileContextItem,
    SessionProfileMemory,
    SessionProfileRecord,
    validate_session_profile_apps,
    validate_session_profile_context_items,
)


@dataclass(frozen=True, slots=True)
class SessionProfileSuggestion:
    suggestion_id: str
    name: str
    description: str
    apps: tuple[SessionProfileApp, ...]
    context_items: tuple[SessionProfileContextItem, ...]
    tags: tuple[str, ...]
    created_at: datetime | None = None


def _build_suggestion(
    *,
    suggestion_id: str,
    name: str,
    description: str,
    apps: list[dict[str, object]],
    context_items: list[dict[str, object]],
    tags: tuple[str, ...],
) -> SessionProfileSuggestion:
    return SessionProfileSuggestion(
        suggestion_id=suggestion_id,
        name=name,
        description=description,
        apps=tuple(validate_session_profile_apps(apps)),
        context_items=tuple(validate_session_profile_context_items(context_items)),
        tags=tags,
        created_at=datetime(2026, 5, 4, tzinfo=UTC),
    )


_BUILTIN_SUGGESTIONS: tuple[SessionProfileSuggestion, ...] = (
    _build_suggestion(
        suggestion_id="coding-session",
        name="Coding session",
        description="Prepare a coding-focused session profile around the current project.",
        apps=[
            {"app_alias": "editor", "purpose": "Review and edit project files later if needed.", "requires_confirmation": True},
        ],
        context_items=[
            {"type": "project_brief", "description": "Review the current project brief.", "parameters": {}},
            {"type": "project_recent_activity", "description": "Review recent project activity.", "parameters": {"limit": 10}},
        ],
        tags=("coding", "project"),
    ),
    _build_suggestion(
        suggestion_id="project-review",
        name="Project review",
        description="Prepare a review-focused session profile for the current project.",
        apps=[
            {"app_alias": "notes", "purpose": "Capture review notes later if needed.", "requires_confirmation": True},
        ],
        context_items=[
            {"type": "project_brief", "description": "Review the current project brief.", "parameters": {}},
            {"type": "project_recent_activity", "description": "Check recent project activity.", "parameters": {"limit": 10}},
            {"type": "workflow_list", "description": "Review saved workflows for this project.", "parameters": {}},
        ],
        tags=("review", "project"),
    ),
    _build_suggestion(
        suggestion_id="planning-session",
        name="Planning session",
        description="Prepare a planning-focused session profile with notes and recent project context.",
        apps=[
            {"app_alias": "notes", "purpose": "Capture planning notes later if needed.", "requires_confirmation": True},
        ],
        context_items=[
            {"type": "project_recent_activity", "description": "Check recent project activity.", "parameters": {"limit": 10}},
            {"type": "project_brief", "description": "Review the current project brief.", "parameters": {}},
        ],
        tags=("planning", "project"),
    ),
)


class SessionProfileSuggestionService:
    def __init__(self, session_profile_memory: SessionProfileMemory) -> None:
        self._session_profile_memory = session_profile_memory
        self._suggestions = {suggestion.suggestion_id: suggestion for suggestion in _BUILTIN_SUGGESTIONS}

    def list_suggestions(self) -> tuple[SessionProfileSuggestion, ...]:
        return tuple(self._suggestions.values())

    def get_suggestion(self, suggestion_id: str) -> SessionProfileSuggestion | None:
        return self._suggestions.get(str(suggestion_id).strip())

    def save_suggestion(
        self,
        suggestion_id: str,
        *,
        name: str | None = None,
        project_id: str | None = None,
    ) -> SessionProfileRecord:
        suggestion = self.get_suggestion(suggestion_id)
        if suggestion is None:
            raise KeyError(suggestion_id)
        profile_name = name.strip() if name and name.strip() else suggestion.name
        return self._session_profile_memory.create_profile(
            name=profile_name,
            description=suggestion.description,
            apps=[app.to_dict() for app in suggestion.apps],
            context_items=[item.to_dict() for item in suggestion.context_items],
            associated_project_id=project_id,
            tags=suggestion.tags,
        )
