from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from execution.safety.app_allowlist import AppAllowlist
from memory.core.workflow_memory import WorkflowRecord, WorkflowStep


@dataclass(frozen=True, slots=True)
class WorkflowPreviewStep:
    step_id: str
    original_step_type: str
    description: str
    status: str
    reason: str | None = None
    mapped_action: str | None = None


@dataclass(frozen=True, slots=True)
class WorkflowPreview:
    preview_id: str
    workflow_id: str
    workflow_name: str
    associated_project_id: str | None
    created_at: datetime
    steps: tuple[WorkflowPreviewStep, ...]


_READ_ONLY_STEP_REASONS = {
    "inspect_project": "read-only project inspection",
    "list_project_files": "read-only project file listing",
    "show_project_brief": "read-only project brief",
    "show_recent_activity": "read-only recent activity summary",
    "show_workspace_plan": "read-only workspace planning",
}


class WorkflowPreviewPlanner:
    def __init__(self, *, app_allowlist: AppAllowlist) -> None:
        self._app_allowlist = app_allowlist

    def preview(self, workflow: WorkflowRecord) -> WorkflowPreview:
        steps = tuple(self._preview_step(step) for step in workflow.steps)
        return WorkflowPreview(
            preview_id=str(uuid4()),
            workflow_id=workflow.workflow_id,
            workflow_name=workflow.name,
            associated_project_id=workflow.associated_project_id,
            created_at=datetime.now(UTC),
            steps=steps,
        )

    def _preview_step(self, step: WorkflowStep) -> WorkflowPreviewStep:
        step_type = step.type.strip()
        if step_type in _READ_ONLY_STEP_REASONS:
            return WorkflowPreviewStep(
                step_id=str(uuid4()),
                original_step_type=step_type,
                description=step.description,
                status="executable",
                reason=_READ_ONLY_STEP_REASONS[step_type],
            )

        if step_type == "open_allowed_app":
            app_alias = str(step.parameters.get("app", "")).strip()
            if not app_alias:
                return WorkflowPreviewStep(
                    step_id=str(uuid4()),
                    original_step_type=step_type,
                    description=step.description,
                    status="blocked",
                    reason="missing app alias",
                )
            resolution = self._app_allowlist.resolve_match(app_alias)
            if resolution.ambiguous:
                return WorkflowPreviewStep(
                    step_id=str(uuid4()),
                    original_step_type=step_type,
                    description=step.description,
                    status="blocked",
                    reason="app alias is ambiguous",
                )
            if resolution.resolved_app is None:
                return WorkflowPreviewStep(
                    step_id=str(uuid4()),
                    original_step_type=step_type,
                    description=step.description,
                    status="blocked",
                    reason="app alias is not allowlisted",
                )
            return WorkflowPreviewStep(
                step_id=str(uuid4()),
                original_step_type=step_type,
                description=step.description,
                status="requires_confirmation",
                reason="guarded allowlisted app opening",
                mapped_action=f"open {resolution.resolved_app.name}",
            )

        return WorkflowPreviewStep(
            step_id=str(uuid4()),
            original_step_type=step_type,
            description=step.description,
            status="unsupported",
            reason="step type is not executable in Phase 3",
        )
