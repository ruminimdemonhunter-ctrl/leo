from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from memory.core.project_memory import ProjectWorkspace
from perception.files.project_inspector import ProjectBrief


@dataclass(frozen=True, slots=True)
class WorkspacePreparationStep:
    step_id: str
    type: str
    description: str
    safe_to_execute_later: bool
    requires_confirmation: bool
    source: str


@dataclass(frozen=True, slots=True)
class WorkspacePreparationPlan:
    plan_id: str
    project_id: str
    project_name: str
    project_path: str
    detected_project_type: str
    recommended_steps: tuple[WorkspacePreparationStep, ...]
    warnings: tuple[str, ...]
    created_at: datetime


class WorkspacePreparationPlanner:
    def plan(
        self,
        *,
        project: ProjectWorkspace,
        brief: ProjectBrief,
        workflow_template_name: str | None = None,
    ) -> WorkspacePreparationPlan:
        detected_type = brief.likely_project_type
        steps: list[WorkspacePreparationStep] = []
        warnings: list[str] = []

        steps.append(
            self._step(
                "inspect_project",
                "Review the current project brief before making changes.",
                safe_to_execute_later=True,
                requires_confirmation=False,
                source="project_inspector",
            )
        )
        steps.append(
            self._step(
                "review_project_files",
                "Review the direct project files and folders to confirm the workspace layout.",
                safe_to_execute_later=True,
                requires_confirmation=False,
                source="project_inspector",
            )
        )
        steps.append(
            self._step(
                "check_recent_activity",
                "Check the newest visible project items for recent activity or unfinished work.",
                safe_to_execute_later=True,
                requires_confirmation=False,
                source="project_inspector",
            )
        )

        if detected_type == "Python project":
            steps.extend(
                [
                    self._step(
                        "review_project_files",
                        "Review key Python entry points such as pyproject.toml, requirements.txt, and main.py if present.",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "review_tests",
                        "Review the tests folder or Python test files before starting work.",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "manual_command_suggestion",
                        "Manual test command suggestion: python -m pytest",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "open_allowed_app",
                        "If you want an editor later, consider /open editor and confirm it manually.",
                        safe_to_execute_later=True,
                        requires_confirmation=True,
                        source="allowlisted_app_guidance",
                    ),
                ]
            )
        elif detected_type == "Flutter project":
            steps.extend(
                [
                    self._step(
                        "review_project_files",
                        "Review pubspec.yaml and the top-level lib and android folders if present.",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "review_tests",
                        "Review the current Flutter test structure before changing code.",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "manual_command_suggestion",
                        "Manual test command suggestion: flutter test",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "open_allowed_app",
                        "If you want an editor later, consider /open editor and confirm it manually.",
                        safe_to_execute_later=True,
                        requires_confirmation=True,
                        source="allowlisted_app_guidance",
                    ),
                ]
            )
        elif detected_type == "Node project":
            steps.extend(
                [
                    self._step(
                        "review_project_files",
                        "Review package.json and the top-level src folder if present.",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "review_tests",
                        "Review the visible Node test structure before making changes.",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "manual_command_suggestion",
                        "Manual test command suggestion: npm test",
                        safe_to_execute_later=True,
                        requires_confirmation=False,
                        source="project_type_rules",
                    ),
                    self._step(
                        "open_allowed_app",
                        "If you want an editor later, consider /open editor and confirm it manually.",
                        safe_to_execute_later=True,
                        requires_confirmation=True,
                        source="allowlisted_app_guidance",
                    ),
                ]
            )
        else:
            steps.append(
                self._step(
                    "review_project_files",
                    "Review the project files manually before choosing the next safe action.",
                    safe_to_execute_later=True,
                    requires_confirmation=False,
                    source="generic_project_rules",
                )
            )
            warnings.append("No specific test command was identified for this project type.")

        if workflow_template_name:
            warnings.append(f"Related workflow template: {workflow_template_name}")

        return WorkspacePreparationPlan(
            plan_id=str(uuid4()),
            project_id=project.id,
            project_name=project.name,
            project_path=project.path,
            detected_project_type=detected_type,
            recommended_steps=tuple(steps),
            warnings=tuple(warnings),
            created_at=datetime.now(UTC),
        )

    @staticmethod
    def _step(
        step_type: str,
        description: str,
        *,
        safe_to_execute_later: bool,
        requires_confirmation: bool,
        source: str,
    ) -> WorkspacePreparationStep:
        return WorkspacePreparationStep(
            step_id=str(uuid4()),
            type=step_type,
            description=description,
            safe_to_execute_later=safe_to_execute_later,
            requires_confirmation=requires_confirmation,
            source=source,
        )
