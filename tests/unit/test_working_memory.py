from core.shared.models import Task
from memory.core.working_memory import WorkingMemory
from perception.system_monitor.state_snapshot import StateSnapshot


def test_working_memory_task_and_context_management() -> None:
    memory = WorkingMemory(max_recent_context=2, max_temporary_entries=2)
    task = Task.create(source="test", goal="g")

    memory.set_active_task(task)
    memory.add_context_snapshot(StateSnapshot.create())
    memory.add_context_snapshot(StateSnapshot.create())
    memory.add_context_snapshot(StateSnapshot.create())
    memory.put_temporary("a", {"x": 1})
    memory.put_temporary("b", {"x": 2})
    memory.put_temporary("c", {"x": 3})

    assert memory.get_active_task(task.task_id) == task
    assert len(memory.get_recent_context(limit=5)) == 2
    assert memory.get_temporary("a") is None
    assert memory.get_temporary("c") == {"x": 3}

    memory.cleanup_session()

    assert memory.get_all_active_tasks() == ()
    assert memory.get_recent_context() == ()
