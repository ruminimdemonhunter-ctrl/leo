from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from intelligence.reasoning.assistant_behavior_router import AssistantBehaviorRouter
from intelligence.reasoning.smart_suggestion_engine import SmartSuggestionEngine

if TYPE_CHECKING:
    from memory.core.memory_manager import MemoryManager
    from perception.files.project_inspector import ProjectInspector


@dataclass(frozen=True, slots=True)
class AssistantPlanStep:
    step_id: str
    type: str
    description: str
    suggested_command: str | None
    requires_confirmation: bool
    source: str


@dataclass(frozen=True, slots=True)
class AssistantPlan:
    assistant_plan_id: str
    original_request: str
    interpreted_goal: str
    current_project_id: str | None
    recommended_steps: tuple[AssistantPlanStep, ...]
    warnings: tuple[str, ...]
    created_at: datetime


class AssistantPlanService:
    """Builds a safe, deterministic assistant plan from local state only."""

    def __init__(
        self,
        *,
        memory_manager: "MemoryManager",
        suggestion_engine: SmartSuggestionEngine,
        behavior_router: AssistantBehaviorRouter,
    ) -> None:
        self._memory_manager = memory_manager
        self._suggestion_engine = suggestion_engine
        self._behavior_router = behavior_router

    def create_plan(self, request: str, *, project_inspector: "ProjectInspector") -> AssistantPlan:
        normalized_request = " ".join(request.strip().split())
        created_at = datetime.now(UTC)
        steps: list[AssistantPlanStep] = []
        warnings: list[str] = []

        current_project = self._memory_manager.get_current_project_workspace()
        current_project_id = current_project.id if current_project is not None else None

        preferences = self._memory_manager.list_preferences()
        session_profiles = self._memory_manager.list_session_profiles()
        workflow_patterns = self._memory_manager.list_workflow_patterns(current_project_id)
        project_memories = (
            self._memory_manager.list_project_memories(current_project_id) if current_project_id is not None else []
        )
        suggestions = self._suggestion_engine.generate(project_inspector=project_inspector)
        route = self._behavior_router.route(normalized_request)
        lower_request = normalized_request.lower()

        if current_project is not None:
            steps.append(
                self._step(
                    step_type="project",
                    description=f"Review the current project '{current_project.name}'.",
                    suggested_command="/project brief",
                    requires_confirmation=False,
                    source=f"project:{current_project.id}",
                )
            )
            try:
                recent_activity = project_inspector.recent_activity(current_project, limit=5)
            except Exception:
                recent_activity = None
            if recent_activity is not None and recent_activity.items:
                steps.append(
                    self._step(
                        step_type="project",
                        description=f"Review {len(recent_activity.items)} recent project item(s).",
                        suggested_command="/project recent",
                        requires_confirmation=False,
                        source=f"activity:{recent_activity.summary_id}",
                    )
                )
            steps.append(
                self._step(
                    step_type="project",
                    description="Create a safe workspace review plan for the current project.",
                    suggested_command="/workspace plan",
                    requires_confirmation=False,
                    source=f"project:{current_project.id}",
                )
            )
        else:
            warnings.append("No current project is selected, so project-specific guidance is limited.")

        preferred_editor = next(
            (item for item in preferences if item.category == "app" and item.key == "preferred_editor"),
            None,
        )
        editor_name = _extract_editor_name(preferred_editor.value) if preferred_editor is not None else None
        if editor_name is not None:
            steps.append(
                self._step(
                    step_type="app",
                    description=f"Open the preferred editor '{editor_name}' through the guarded open flow.",
                    suggested_command=f"/open {editor_name}",
                    requires_confirmation=True,
                    source=f"preference:{preferred_editor.preference_id}",
                )
            )

        if project_memories:
            steps.append(
                self._step(
                    step_type="memory",
                    description=f"Review {len(project_memories)} saved project memory item(s).",
                    suggested_command="/project memory list",
                    requires_confirmation=False,
                    source=f"project:{current_project_id}",
                )
            )

        matching_profiles = [
            profile
            for profile in session_profiles
            if current_project_id is None or profile.associated_project_id in {None, current_project_id}
        ]
        if matching_profiles:
            steps.append(
                self._step(
                    step_type="session",
                    description="Review saved session profiles that can support this request.",
                    suggested_command="/session profiles",
                    requires_confirmation=False,
                    source=f"session-profile:{matching_profiles[0].profile_id}",
                )
            )

        if workflow_patterns:
            top_pattern = max(
                workflow_patterns,
                key=lambda pattern: (pattern.usage_count, pattern.success_count, pattern.updated_at),
            )
            workflow = self._memory_manager.get_workflow(top_pattern.workflow_id)
            if workflow is not None:
                steps.append(
                    self._step(
                        step_type="workflow",
                        description=f"Preview the most-used workflow '{workflow.name}'.",
                        suggested_command=f"/workflow preview {workflow.workflow_id}",
                        requires_confirmation=False,
                        source=f"workflow-pattern:{top_pattern.pattern_id}",
                    )
                )

        if "coding session" in lower_request:
            interpreted_goal = "Prepare a safe coding session plan from current project context."
        elif route.route_type != "conversation" and route.command is not None:
            interpreted_goal = f"Use local assistant capabilities for: {normalized_request}"
            steps.append(
                self._step(
                    step_type=route.route_type,
                    description=f"Use the routed local capability for this request: {route.reason}",
                    suggested_command=route.command,
                    requires_confirmation=route.command.startswith("/open "),
                    source="router",
                )
            )
        else:
            interpreted_goal = _interpret_goal(normalized_request)
            steps.append(
                self._step(
                    step_type="check",
                    description="Start with a broad local state review before deciding on next steps.",
                    suggested_command="/check all",
                    requires_confirmation=False,
                    source="fallback",
                )
            )
            steps.append(
                self._step(
                    step_type="suggestion",
                    description="Review local suggestions derived from saved state.",
                    suggested_command="/suggest",
                    requires_confirmation=False,
                    source="fallback",
                )
            )

        if not preferences:
            steps.append(
                self._step(
                    step_type="memory",
                    description="Consider saving a preferred editor for future local planning.",
                    suggested_command="/memory set preference app preferred_editor vscode",
                    requires_confirmation=False,
                    source="preferences:none",
                )
            )

        for suggestion in suggestions:
            if suggestion.recommended_command in {"/workspace plan", "/project recent", "/session profiles"}:
                steps.append(
                    self._step(
                        step_type=suggestion.suggestion_type,
                        description=suggestion.title,
                        suggested_command=suggestion.recommended_command,
                        requires_confirmation=suggestion.recommended_command.startswith("/open "),
                        source=suggestion.source_refs[0] if suggestion.source_refs else "suggestion",
                    )
                )

        return AssistantPlan(
            assistant_plan_id=str(uuid4()),
            original_request=normalized_request,
            interpreted_goal=interpreted_goal,
            current_project_id=current_project_id,
            recommended_steps=_dedupe_plan_steps(steps),
            warnings=tuple(warnings),
            created_at=created_at,
        )

    @staticmethod
    def _step(
        *,
        step_type: str,
        description: str,
        suggested_command: str | None,
        requires_confirmation: bool,
        source: str,
    ) -> AssistantPlanStep:
        return AssistantPlanStep(
            step_id=str(uuid4()),
            type=step_type,
            description=description,
            suggested_command=suggested_command,
            requires_confirmation=requires_confirmation,
            source=source,
        )


def _dedupe_plan_steps(steps: list[AssistantPlanStep]) -> tuple[AssistantPlanStep, ...]:
    deduped: list[AssistantPlanStep] = []
    seen: set[tuple[str, str | None]] = set()
    for step in steps:
        key = (step.type, step.suggested_command)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(step)
    return tuple(deduped)


def _extract_editor_name(value: object) -> str | None:
    if isinstance(value, str):
        normalized = value.strip()
        return normalized or None
    if isinstance(value, dict):
        candidate = value.get("name")
        if isinstance(candidate, str):
            normalized = candidate.strip()
            return normalized or None
    return None


def _interpret_goal(request: str) -> str:
    if not request:
        return "Review safe local assistant options."
    return f"Create a safe local assistant plan for: {request}"
