from core.shared.enums import PriorityLevel, TaskStatus
from core.shared.models import Task


def test_task_creation_defaults() -> None:
    task = Task.create(source="test", goal="verify architecture")

    assert task.task_id
    assert task.source == "test"
    assert task.goal == "verify architecture"
    assert task.status == TaskStatus.PENDING
    assert task.priority == PriorityLevel.NORMAL
    assert task.context == {}
    assert task.metadata == {}
    assert task.updated_at == task.created_at


def test_task_serialization_roundtrip() -> None:
    task = Task.create(
        source="planner",
        goal="execute plan",
        context={"scope": "unit"},
        metadata={"owner": "core"},
    )

    restored = Task.from_dict(task.to_dict())

    assert restored == task
