from pathlib import Path

from execution.adapters.application_launcher import ApplicationLauncher
from execution.adapters.manual_workflow_executor import ManualWorkflowExecutor, PendingWorkflowPreview
from execution.safety.app_allowlist import AppAllowlist
from intelligence.planning.workflow_preview_planner import WorkflowPreviewPlanner
from intelligence.planning.workspace_preparation_planner import WorkspacePreparationPlanner
from memory.core.project_memory import ProjectWorkspace
from memory.core.workflow_memory import WorkflowMemory
from perception.files.project_inspector import ProjectInspector


class _SuccessLauncher(ApplicationLauncher):
    def open_app(self, resolved_app):  # type: ignore[override]
        from execution.core.execution_result import ExecutionResult

        return ExecutionResult.create(action_id="workflow.open", success=True, execution_time_ms=1)


def _allowlist_config(path: Path) -> Path:
    path.write_text(
        "\n".join(
            [
                "apps:",
                "  notepad:",
                "    aliases:",
                "      - editor",
                "    windows:",
                '      command: "notepad"',
            ]
        ),
        encoding="utf-8",
    )
    return path


def test_workflow_preview_marks_supported_and_unsupported_steps(sandbox_tmp_path: Path) -> None:
    config_path = _allowlist_config(sandbox_tmp_path / "allowlist.yaml")
    allowlist = AppAllowlist.load(str(config_path))
    workflow = WorkflowMemory().create_workflow(
        name="coding",
        description="Coding flow",
        steps=[
            {"type": "inspect_project", "parameters": {}, "description": "Inspect"},
            {"type": "open_allowed_app", "parameters": {"app": "editor"}, "description": "Open editor"},
            {"type": "summarize_project_state", "parameters": {}, "description": "Unsupported"},
        ],
    )

    preview = WorkflowPreviewPlanner(app_allowlist=allowlist).preview(workflow)

    assert preview.steps[0].status == "executable"
    assert preview.steps[1].status == "requires_confirmation"
    assert preview.steps[2].status == "unsupported"


def test_manual_workflow_executor_executes_supported_and_skips_unsupported(sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    workspace = ProjectWorkspace.create(name="leo", path=str(project_root))
    config_path = _allowlist_config(sandbox_tmp_path / "allowlist.yaml")
    allowlist = AppAllowlist.load(str(config_path))
    workflow = WorkflowMemory().create_workflow(
        name="coding",
        description="Coding flow",
        steps=[
            {"type": "inspect_project", "parameters": {}, "description": "Inspect"},
            {"type": "list_project_files", "parameters": {"limit": 10}, "description": "List files"},
            {"type": "open_allowed_app", "parameters": {"app": "editor"}, "description": "Open editor"},
            {"type": "summarize_project_state", "parameters": {}, "description": "Unsupported"},
        ],
        associated_project_id=workspace.id,
    )
    preview = WorkflowPreviewPlanner(app_allowlist=allowlist).preview(workflow)
    pending = PendingWorkflowPreview(preview=preview, workflow=workflow, project=workspace)

    result = ManualWorkflowExecutor(
        project_inspector=ProjectInspector(project_root=sandbox_tmp_path),
        workspace_preparation_planner=WorkspacePreparationPlanner(),
        app_allowlist=allowlist,
        application_launcher=_SuccessLauncher(),
    ).execute(pending)

    statuses = [step.status for step in result.step_results]
    assert statuses.count("executed") >= 3
    assert "skipped" in statuses
    assert result.status in {"completed", "completed_with_skips"}


def test_manual_workflow_executor_rejects_disallowed_app_and_missing_project(sandbox_tmp_path: Path) -> None:
    config_path = _allowlist_config(sandbox_tmp_path / "allowlist.yaml")
    allowlist = AppAllowlist.load(str(config_path))
    project_root = sandbox_tmp_path / "gone"
    project_root.mkdir()
    workspace = ProjectWorkspace.create(name="leo", path=str(project_root))
    workflow = WorkflowMemory().create_workflow(
        name="bad",
        description="Bad flow",
        steps=[{"type": "open_allowed_app", "parameters": {"app": "missing"}, "description": "Bad app"}],
        associated_project_id=workspace.id,
    )
    preview = WorkflowPreviewPlanner(app_allowlist=allowlist).preview(workflow)
    pending = PendingWorkflowPreview(preview=preview, workflow=workflow, project=workspace)

    project_root.rmdir()
    result = ManualWorkflowExecutor(
        project_inspector=ProjectInspector(project_root=sandbox_tmp_path),
        workspace_preparation_planner=WorkspacePreparationPlanner(),
        app_allowlist=allowlist,
        application_launcher=_SuccessLauncher(),
    ).execute(pending)

    assert result.status == "failed"
