from memory.core.episodic_memory import EpisodicMemory
from memory.core.memory_record import MemoryRecord


def test_episodic_memory_append_and_queries(sandbox_tmp_path) -> None:
    episodic = EpisodicMemory(sandbox_tmp_path / "episodic.db")

    record_a = MemoryRecord.create(
        memory_type="task",
        source="orchestrator",
        payload={"task": {"task_id": "t1"}},
        tags=("task", "running"),
        metadata={"task_id": "t1"},
    )
    record_b = MemoryRecord.create(
        memory_type="execution_result",
        source="execution",
        payload={"source_task_id": "t1"},
        tags=("execution", "passed"),
    )

    episodic.append_record(record_a)
    episodic.append_record(record_b)

    assert len(episodic.query_recent_history(limit=10)) == 2
    assert len(episodic.query_by_tags(("task",))) == 1
    assert len(episodic.query_by_task_id("t1")) == 2
