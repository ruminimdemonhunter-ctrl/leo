import pytest

from memory.core.workflow_memory import WorkflowMemory, validate_workflow_steps
from memory.core.workflow_templates import WorkflowTemplateService


def test_list_and_get_workflow_templates() -> None:
    service = WorkflowTemplateService(WorkflowMemory())

    templates = service.list_templates()
    template = service.get_template("project-status-check")

    assert len(templates) >= 4
    assert template is not None
    assert template.name == "Project status check"
    assert template.category == "project"


def test_workflow_template_steps_are_valid() -> None:
    service = WorkflowTemplateService(WorkflowMemory())

    for template in service.list_templates():
        assert validate_workflow_steps([step.to_dict() for step in template.steps])


def test_unknown_workflow_template_is_rejected() -> None:
    service = WorkflowTemplateService(WorkflowMemory())

    with pytest.raises(KeyError):
        service.create_workflow_from_template("missing-template")


def test_create_workflow_from_template_links_project() -> None:
    service = WorkflowTemplateService(WorkflowMemory())

    workflow = service.create_workflow_from_template(
        "coding-session-preparation",
        name="Prep session",
        project_id="project-123",
    )

    assert workflow.name == "Prep session"
    assert workflow.associated_project_id == "project-123"
    assert workflow.tags
    assert workflow.steps[1].type == "open_allowed_app"
    assert workflow.steps[1].parameters["app"] == "vscode"
