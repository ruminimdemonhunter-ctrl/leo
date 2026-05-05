from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from memory.core.memory_manager import MemoryManager
    from perception.files.project_inspector import ProjectInspector


@dataclass(frozen=True, slots=True)
class SmartSuggestion:
    suggestion_id: str
    suggestion_type: str
    title: str
    reason: str
    recommended_command: str | None
    confidence: str
    created_at: datetime
    source_refs: tuple[str, ...]


class SmartSuggestionEngine:
    """Deterministic local suggestion generation from project state and explicit memories."""

    def __init__(self, *, memory_manager: "MemoryManager") -> None:
        self._memory_manager = memory_manager

    def generate(self, *, project_inspector: "ProjectInspector") -> tuple[SmartSuggestion, ...]:
        suggestions: list[SmartSuggestion] = []
        seen: set[tuple[str, str, str | None]] = set()

        current_project = self._memory_manager.get_current_project_workspace()
        preferences = self._memory_manager.list_preferences()
        session_profiles = self._memory_manager.list_session_profiles()
        workflow_patterns = self._memory_manager.list_workflow_patterns(
            current_project.id if current_project is not None else None
        )

        if current_project is not None:
            self._append_unique(
                suggestions,
                seen,
                suggestion_type="project",
                title="Review the current project brief",
                reason=f"Project '{current_project.name}' is selected and ready for inspection.",
                recommended_command="/project brief",
                confidence="high",
                source_refs=(f"project:{current_project.id}",),
            )
            self._append_unique(
                suggestions,
                seen,
                suggestion_type="project",
                title="Plan a safe workspace check",
                reason=f"Project '{current_project.name}' can be reviewed safely with the workspace planner.",
                recommended_command="/workspace plan",
                confidence="moderate",
                source_refs=(f"project:{current_project.id}",),
            )
            try:
                recent_activity = project_inspector.recent_activity(current_project, limit=5)
            except Exception:
                recent_activity = None
            if recent_activity is not None and recent_activity.items:
                self._append_unique(
                    suggestions,
                    seen,
                    suggestion_type="project",
                    title="Review recent project activity",
                    reason=f"Recent changes were found in '{current_project.name}'.",
                    recommended_command="/project recent",
                    confidence="high",
                    source_refs=(f"project:{current_project.id}", f"activity:{recent_activity.summary_id}"),
                )
            try:
                brief = project_inspector.brief(current_project)
            except Exception:
                brief = None
            if brief is not None and brief.file_count > 0:
                self._append_unique(
                    suggestions,
                    seen,
                    suggestion_type="memory",
                    title="Review project memories for the current workspace",
                    reason=f"Project '{current_project.name}' has structure that may benefit from saved notes and context.",
                    recommended_command="/project memory list",
                    confidence="moderate",
                    source_refs=(f"project:{current_project.id}",),
                )

        if workflow_patterns:
            top_pattern = max(
                workflow_patterns,
                key=lambda pattern: (pattern.usage_count, pattern.success_count, pattern.updated_at),
            )
            workflow = self._memory_manager.get_workflow(top_pattern.workflow_id)
            if workflow is not None:
                self._append_unique(
                    suggestions,
                    seen,
                    suggestion_type="workflow",
                    title=f"Preview your most-used workflow: {top_pattern.workflow_name}",
                    reason=f"This workflow has been used {top_pattern.usage_count} time(s).",
                    recommended_command=f"/workflow preview {top_pattern.workflow_id}",
                    confidence="high" if top_pattern.usage_count > 1 else "moderate",
                    source_refs=(f"workflow-pattern:{top_pattern.pattern_id}", f"workflow:{top_pattern.workflow_id}"),
                )

        preferred_editor = next(
            (preference for preference in preferences if preference.category == "app" and preference.key == "preferred_editor"),
            None,
        )
        if preferred_editor is not None:
            editor_value = _extract_preferred_editor_value(preferred_editor.value)
            if editor_value is not None:
                self._append_unique(
                    suggestions,
                    seen,
                    suggestion_type="system",
                    title=f"Open your preferred editor: {editor_value}",
                    reason="A preferred editor is already saved in explicit preferences.",
                    recommended_command=f"/open {editor_value}",
                    confidence="moderate",
                    source_refs=(f"preference:{preferred_editor.preference_id}",),
                )
        elif not preferences:
            self._append_unique(
                suggestions,
                seen,
                suggestion_type="memory",
                title="Set a preferred editor",
                reason="No preferences are saved yet, so editor choice is not pinned.",
                recommended_command="/memory set preference app preferred_editor vscode",
                confidence="moderate",
                source_refs=("preferences:none",),
            )

        if session_profiles:
            self._append_unique(
                suggestions,
                seen,
                suggestion_type="session",
                title="Review saved session profiles",
                reason=f"{len(session_profiles)} saved session profile(s) are available for reuse.",
                recommended_command="/session profiles",
                confidence="moderate",
                source_refs=tuple(f"session-profile:{profile.profile_id}" for profile in session_profiles[:3]),
            )
        else:
            self._append_unique(
                suggestions,
                seen,
                suggestion_type="session",
                title="Review built-in session suggestions",
                reason="No saved session profiles are available yet.",
                recommended_command="/session suggestions",
                confidence="low",
                source_refs=("session-profiles:none",),
            )

        return tuple(suggestions)

    @staticmethod
    def _append_unique(
        suggestions: list[SmartSuggestion],
        seen: set[tuple[str, str, str | None]],
        *,
        suggestion_type: str,
        title: str,
        reason: str,
        recommended_command: str | None,
        confidence: str,
        source_refs: tuple[str, ...],
    ) -> None:
        key = (suggestion_type, title, recommended_command)
        if key in seen:
            return
        seen.add(key)
        suggestions.append(
            SmartSuggestion(
                suggestion_id=str(uuid4()),
                suggestion_type=suggestion_type,
                title=title,
                reason=reason,
                recommended_command=recommended_command,
                confidence=confidence,
                created_at=datetime.now(UTC),
                source_refs=source_refs,
            )
        )


def _extract_preferred_editor_value(value: object) -> str | None:
    if isinstance(value, str):
        normalized = value.strip()
        return normalized or None
    if isinstance(value, dict):
        candidate = value.get("name")
        if isinstance(candidate, str):
            normalized = candidate.strip()
            return normalized or None
    return None
