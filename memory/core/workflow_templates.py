from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from memory.core.workflow_memory import WorkflowMemory, WorkflowRecord, WorkflowStep, validate_workflow_steps


@dataclass(frozen=True, slots=True)
class WorkflowTemplate:
    template_id: str
    name: str
    description: str
    category: str
    steps: tuple[WorkflowStep, ...]
    tags: tuple[str, ...]
    created_at: datetime | None = None


def _build_template(
    *,
    template_id: str,
    name: str,
    description: str,
    category: str,
    steps: list[dict[str, object]],
    tags: tuple[str, ...],
) -> WorkflowTemplate:
    return WorkflowTemplate(
        template_id=template_id,
        name=name,
        description=description,
        category=category,
        steps=tuple(validate_workflow_steps(steps)),
        tags=tags,
        created_at=datetime(2026, 5, 4, tzinfo=UTC),
    )


_BUILTIN_TEMPLATES: tuple[WorkflowTemplate, ...] = (
    _build_template(
        template_id="project-status-check",
        name="Project status check",
        description="Inspect the current project and summarize its current state.",
        category="project",
        steps=[
            {"type": "inspect_project", "parameters": {"scope": "current"}, "description": "Inspect the current project."},
            {"type": "list_project_files", "parameters": {"limit": 30}, "description": "List direct project files."},
            {"type": "summarize_project_state", "parameters": {}, "description": "Summarize the current project state."},
        ],
        tags=("project", "status"),
    ),
    _build_template(
        template_id="coding-session-preparation",
        name="Coding session preparation",
        description="Prepare a structured coding session around the current project.",
        category="coding",
        steps=[
            {"type": "inspect_project", "parameters": {"scope": "current"}, "description": "Inspect the current project."},
            {"type": "open_allowed_app", "parameters": {"app": "vscode"}, "description": "Open the approved editor if you choose to later."},
            {"type": "show_project_brief", "parameters": {}, "description": "Show a concise project brief."},
            {"type": "plan_next_task", "parameters": {}, "description": "Plan the next task for the session."},
        ],
        tags=("coding", "project", "prep"),
    ),
    _build_template(
        template_id="test-run-preparation",
        name="Test run preparation",
        description="Inspect the project and prepare a manual test run plan.",
        category="testing",
        steps=[
            {"type": "inspect_project", "parameters": {"scope": "current"}, "description": "Inspect the current project."},
            {"type": "identify_test_command", "parameters": {}, "description": "Identify the likely manual test command."},
            {"type": "create_manual_test_plan", "parameters": {}, "description": "Create a safe manual test plan."},
        ],
        tags=("testing", "project"),
    ),
    _build_template(
        template_id="file-organization-review",
        name="File organization review",
        description="Inspect a location and prepare a safe file organization review flow.",
        category="files",
        steps=[
            {"type": "inspect_location", "parameters": {"location": "project"}, "description": "Inspect the selected location."},
            {"type": "plan_file_organization", "parameters": {"location": "project"}, "description": "Plan file organization steps."},
            {"type": "preview_file_changes", "parameters": {"location": "project"}, "description": "Preview proposed file changes safely."},
        ],
        tags=("files", "organization", "review"),
    ),
)


class WorkflowTemplateService:
    def __init__(self, workflow_memory: WorkflowMemory) -> None:
        self._workflow_memory = workflow_memory
        self._templates = {template.template_id: template for template in _BUILTIN_TEMPLATES}

    def list_templates(self) -> tuple[WorkflowTemplate, ...]:
        return tuple(self._templates.values())

    def get_template(self, template_id: str) -> WorkflowTemplate | None:
        return self._templates.get(str(template_id).strip())

    def create_workflow_from_template(
        self,
        template_id: str,
        *,
        name: str | None = None,
        project_id: str | None = None,
    ) -> WorkflowRecord:
        template = self.get_template(template_id)
        if template is None:
            raise KeyError(template_id)
        workflow_name = name.strip() if name and name.strip() else template.name
        return self._workflow_memory.create_workflow(
            name=workflow_name,
            description=template.description,
            steps=[step.to_dict() for step in template.steps],
            associated_project_id=project_id,
            tags=template.tags,
        )
