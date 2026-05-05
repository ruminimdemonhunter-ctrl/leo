import pytest

from memory.core.workflow_memory import WorkflowMemory


def test_workflow_memory_create_list_update_and_delete() -> None:
    workflows = WorkflowMemory()
    workflow = workflows.create_workflow(
        name="status check",
        description="Inspect runtime state",
        steps=[
            {"type": "open_app", "parameters": {"app": "notepad"}, "description": "Open notepad"},
            {"type": "inspect_project", "parameters": {"scope": "current"}, "description": "Inspect project"},
        ],
        tags=("system",),
    )

    listed = workflows.list_workflows()
    updated = workflows.update_workflow(workflow.workflow_id, {"description": "Updated description"})
    loaded = workflows.get_workflow(workflow.workflow_id)
    deleted = workflows.delete_workflow(workflow.workflow_id)

    assert len(listed) == 1
    assert updated is not None
    assert loaded is not None
    assert loaded.steps[0].type == "open_app"
    assert loaded.description == "Updated description"
    assert deleted is True
    assert workflows.get_workflow(workflow.workflow_id) is None


def test_workflow_memory_rejects_invalid_structure() -> None:
    workflows = WorkflowMemory()

    with pytest.raises(ValueError):
        workflows.create_workflow(
            name="broken",
            description="bad",
            steps=[{"type": "open_app", "description": "missing parameters"}],
        )
