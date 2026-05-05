from intelligence.reasoning import task_reasoner as task_reasoner_module
from intelligence.reasoning.task_reasoner import TaskReasoner
from memory.core import LocalTask, NoteEntry


def test_task_reasoner_detects_exact_duplicates() -> None:
    tasks = [
        LocalTask.create(text="study physics at 7"),
        LocalTask.create(text="study physics at 7"),
    ]

    analysis = TaskReasoner().analyze(tasks)

    assert analysis.duplicate_groups == [["study physics at 7", "study physics at 7"]]


def test_task_reasoner_detects_normalized_duplicates() -> None:
    tasks = [
        LocalTask.create(text="Study physics at 7!"),
        LocalTask.create(text="study   physics at 7"),
    ]

    analysis = TaskReasoner().analyze(tasks)

    assert len(analysis.duplicate_groups) == 1
    assert analysis.duplicate_groups[0] == ["Study physics at 7!", "study   physics at 7"]


def test_task_reasoner_detects_vague_tasks() -> None:
    tasks = [
        LocalTask.create(text="study"),
        LocalTask.create(text="project"),
        LocalTask.create(text="study physics chapter 4"),
    ]

    analysis = TaskReasoner().analyze(tasks)

    assert "study" in analysis.vague_tasks
    assert "project" in analysis.vague_tasks
    assert "study physics chapter 4" not in analysis.vague_tasks


def test_task_reasoner_detects_time_related_tasks() -> None:
    tasks = [
        LocalTask.create(text="study physics at 7"),
        LocalTask.create(text="revise chemistry tomorrow"),
        LocalTask.create(text="read notes"),
    ]

    analysis = TaskReasoner().analyze(tasks)

    assert "study physics at 7" in analysis.time_related_tasks
    assert "revise chemistry tomorrow" in analysis.time_related_tasks
    assert "read notes" not in analysis.time_related_tasks


def test_task_reasoner_suggests_time_related_specific_task_first() -> None:
    tasks = [
        LocalTask.create(text="study"),
        LocalTask.create(text="study physics at 7"),
        LocalTask.create(text="revise chemistry chapter 3"),
    ]

    suggestion = TaskReasoner().suggest_next_task(tasks)

    assert suggestion == "study physics at 7"


def test_task_reasoner_falls_back_to_non_vague_task() -> None:
    tasks = [
        LocalTask.create(text="study"),
        LocalTask.create(text="revise chemistry chapter 3"),
    ]

    suggestion = TaskReasoner().suggest_next_task(tasks)

    assert suggestion == "revise chemistry chapter 3"


def test_task_reasoner_handles_no_tasks() -> None:
    suggestion = TaskReasoner().suggest_next_task([])
    analysis = TaskReasoner().analyze([])

    assert suggestion == "No open tasks. Add one clear task."
    assert analysis.possible_blocker == "No clear task captured."
    assert analysis.suggested_plan == ["Add one task with /task add <your task>"]


def test_task_reasoning_env_limits_and_invalid_values(monkeypatch) -> None:
    monkeypatch.setenv("LEO_TASK_REASONING_TASK_LIMIT", "30")
    monkeypatch.setenv("LEO_TASK_REASONING_NOTE_LIMIT", "15")
    assert task_reasoner_module.get_task_reasoning_task_limit() == 30
    assert task_reasoner_module.get_task_reasoning_note_limit() == 15

    monkeypatch.setenv("LEO_TASK_REASONING_TASK_LIMIT", "bad")
    monkeypatch.setenv("LEO_TASK_REASONING_NOTE_LIMIT", "0")
    assert task_reasoner_module.get_task_reasoning_task_limit() == 50
    assert task_reasoner_module.get_task_reasoning_note_limit() == 20
