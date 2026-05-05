from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from execution.adapters.application_launcher import ApplicationLauncher
from execution.safety.app_allowlist import AppAllowlist
from intelligence.planning.workspace_preparation_planner import WorkspacePreparationPlanner
from intelligence.planning.workflow_preview_planner import WorkflowPreview
from memory.core.project_memory import ProjectWorkspace
from memory.core.workflow_memory import WorkflowRecord
from perception.files.project_inspector import ProjectInspector


@dataclass(frozen=True, slots=True)
class PendingWorkflowPreview:
    preview: WorkflowPreview
    workflow: WorkflowRecord
    project: ProjectWorkspace | None
    requested_target: str | None = None


@dataclass(frozen=True, slots=True)
class WorkflowStepExecutionResult:
    step_id: str
    step_type: str
    status: str
    message: str
    audit_reference: str | None = None


@dataclass(frozen=True, slots=True)
class WorkflowExecutionResult:
    execution_id: str
    preview_id: str
    workflow_id: str
    status: str
    step_results: tuple[WorkflowStepExecutionResult, ...]


class ManualWorkflowExecutor:
    def __init__(
        self,
        *,
        project_inspector: ProjectInspector,
        workspace_preparation_planner: WorkspacePreparationPlanner,
        app_allowlist: AppAllowlist,
        application_launcher: ApplicationLauncher,
    ) -> None:
        self._project_inspector = project_inspector
        self._workspace_preparation_planner = workspace_preparation_planner
        self._app_allowlist = app_allowlist
        self._application_launcher = application_launcher

    def execute(self, pending: PendingWorkflowPreview) -> WorkflowExecutionResult:
        project = self._revalidate_project(pending)
        if project is None:
            execution_id = str(uuid4())
            return WorkflowExecutionResult(
                execution_id=execution_id,
                preview_id=pending.preview.preview_id,
                workflow_id=pending.workflow.workflow_id,
                status="failed",
                step_results=(
                    WorkflowStepExecutionResult(
                        step_id=str(uuid4()),
                        step_type="workflow",
                        status="failed",
                        message="Associated project is unavailable.",
                    ),
                ),
            )

        step_results: list[WorkflowStepExecutionResult] = []
        for preview_step, workflow_step in zip(pending.preview.steps, pending.workflow.steps):
            step_results.append(self._execute_step(project, preview_step, workflow_step))

        statuses = {result.status for result in step_results}
        if statuses == {"executed"}:
            overall_status = "completed"
        elif "failed" in statuses and "executed" not in statuses:
            overall_status = "failed"
        else:
            overall_status = "completed_with_skips"

        return WorkflowExecutionResult(
            execution_id=str(uuid4()),
            preview_id=pending.preview.preview_id,
            workflow_id=pending.workflow.workflow_id,
            status=overall_status,
            step_results=tuple(step_results),
        )

    def _execute_step(self, project: ProjectWorkspace, preview_step, workflow_step) -> WorkflowStepExecutionResult:
        step_type = preview_step.original_step_type
        if preview_step.status == "unsupported":
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="skipped",
                message=preview_step.reason or "Unsupported step.",
            )
        if preview_step.status == "blocked":
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="failed",
                message=preview_step.reason or "Blocked step.",
            )

        if step_type == "inspect_project":
            brief = self._project_inspector.brief(project)
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="executed",
                message=f"Inspected project: {brief.name} ({brief.likely_project_type}).",
            )
        if step_type == "list_project_files":
            items = self._project_inspector.list_files(project, limit=int(workflow_step.parameters.get("limit", 30)))
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="executed",
                message=f"Listed {len(items)} direct project items.",
            )
        if step_type == "show_project_brief":
            brief = self._project_inspector.brief(project)
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="executed",
                message=f"Project brief ready for {brief.name}.",
            )
        if step_type == "show_recent_activity":
            summary = self._project_inspector.recent_activity(project, limit=int(workflow_step.parameters.get("limit", 10)))
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="executed",
                message=f"Recent activity loaded with {len(summary.items)} items.",
            )
        if step_type == "show_workspace_plan":
            brief = self._project_inspector.brief(project)
            plan = self._workspace_preparation_planner.plan(project=project, brief=brief)
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="executed",
                message=f"Workspace plan created for {plan.project_name}.",
            )
        if step_type == "open_allowed_app":
            app_alias = str(workflow_step.parameters.get("app", "")).strip()
            resolution = self._app_allowlist.resolve_match(app_alias)
            resolved = resolution.resolved_app
            if resolution.ambiguous or resolved is None:
                return WorkflowStepExecutionResult(
                    step_id=preview_step.step_id,
                    step_type=step_type,
                    status="failed",
                    message="Disallowed or unavailable app alias.",
                )
            if not self._is_preview_available(resolved.command):
                return WorkflowStepExecutionResult(
                    step_id=preview_step.step_id,
                    step_type=step_type,
                    status="failed",
                    message="Application is allowlisted but not available on this system.",
                )
            result = self._application_launcher.open_app(resolved)
            if result.success:
                return WorkflowStepExecutionResult(
                    step_id=preview_step.step_id,
                    step_type=step_type,
                    status="executed",
                    message=f"Opened application: {resolved.name}",
                )
            return WorkflowStepExecutionResult(
                step_id=preview_step.step_id,
                step_type=step_type,
                status="failed",
                message=result.error or f"Failed to open application: {resolved.name}",
            )

        return WorkflowStepExecutionResult(
            step_id=preview_step.step_id,
            step_type=step_type,
            status="skipped",
            message="Unsupported step.",
        )

    @staticmethod
    def _revalidate_project(pending: PendingWorkflowPreview) -> ProjectWorkspace | None:
        project = pending.project
        if project is None:
            return None
        root = Path(project.path)
        try:
            resolved = root.resolve(strict=True)
        except Exception:
            return None
        if resolved.is_symlink() or not resolved.is_dir():
            return None
        return project

    @staticmethod
    def _is_preview_available(command: str) -> bool:
        if shutil.which(command):
            return True
        return command in {"notepad", "calc"}
