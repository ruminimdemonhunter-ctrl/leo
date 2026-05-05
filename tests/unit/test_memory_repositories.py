from datetime import UTC, datetime
from pathlib import Path
import sqlite3

from core.shared.enums import PriorityLevel, TaskStatus
from core.shared.models import Task
from execution.core import ExecutionResult
from memory.repositories import (
    ContextSnapshotRepository,
    ExecutionAuditRepository,
    ExecutionRepository,
    NoteRepository,
    LocalTaskRepository,
    ParsedRequestRepository,
    PreferenceRepository,
    ProjectMemoryRepository,
    ProjectRepository,
    RoutineRepository,
    SessionProfileRepository,
    TaskRepository,
    WorkflowPatternRepository,
    WorkflowRepository,
)
from perception.system_monitor.state_snapshot import StateSnapshot
from perception.text.intent_models import ConfidenceLevel, Intent, ParsedRequest


def test_task_repository_persists_and_loads(sandbox_tmp_path: Path) -> None:
    repo = TaskRepository(sandbox_tmp_path / "memory.db")
    task = Task.create(source="test", goal="goal", status=TaskStatus.RUNNING, priority=PriorityLevel.NORMAL)

    repo.persist(task)

    loaded = repo.get(task.task_id)
    assert loaded == task


def test_execution_repository_persists_and_loads(sandbox_tmp_path: Path) -> None:
    repo = ExecutionRepository(sandbox_tmp_path / "memory.db")
    result = ExecutionResult.create(action_id="a1", success=True, execution_time_ms=9)

    repo.persist(result)

    loaded = repo.get(result.execution_id)
    assert loaded == result


def test_parsed_request_repository_persists_and_loads(sandbox_tmp_path: Path) -> None:
    repo = ParsedRequestRepository(sandbox_tmp_path / "memory.db")
    intent = Intent.create(
        intent_type="system.status",
        confidence=0.7,
        entities=(),
        raw_input="status",
        normalized_input="status",
    )
    parsed = ParsedRequest.create(
        raw_input="status",
        normalized_input="status",
        intent=intent,
        goal={"goal_type": "system.status.summary", "required_context": []},
        confidence_level=ConfidenceLevel.MEDIUM,
    )

    repo.persist(parsed)

    loaded = repo.get(parsed.request_id)
    assert loaded == parsed


def test_context_snapshot_repository_persists_and_loads_recent(sandbox_tmp_path: Path) -> None:
    repo = ContextSnapshotRepository(sandbox_tmp_path / "memory.db")
    snapshot = StateSnapshot.create()

    repo.persist(snapshot)

    recent = repo.recent(limit=1)
    assert len(recent) == 1
    assert recent[0] == snapshot


def test_local_task_repository_persists_lists_and_marks_done(sandbox_tmp_path: Path) -> None:
    repo = LocalTaskRepository(sandbox_tmp_path / "memory.db")
    from memory.core.task_memory import LocalTask

    task = LocalTask.create(text="study physics", session_id="session-1")
    repo.add(task)

    listed = repo.list_tasks(limit=20)
    assert len(listed) == 1
    assert listed[0].text == "study physics"
    assert listed[0].status == "open"

    completed = repo.mark_done(task.id, visible_limit=20)
    assert completed is not None
    assert completed.status == "done"


def test_note_repository_persists_and_lists(sandbox_tmp_path: Path) -> None:
    from memory.core.note_memory import NoteEntry

    repo = NoteRepository(sandbox_tmp_path / "memory.db")
    note = NoteEntry.create(text="Remember LM Studio model config", session_id="session-1")

    repo.add(note)

    listed = repo.list_notes(limit=20)
    assert len(listed) == 1
    assert listed[0].text == note.text


def test_legacy_task_repository_ignores_local_task_rows(sandbox_tmp_path: Path) -> None:
    task_repo = TaskRepository(sandbox_tmp_path / "memory.db")
    local_repo = LocalTaskRepository(sandbox_tmp_path / "memory.db")
    task = Task.create(source="test", goal="goal", status=TaskStatus.RUNNING, priority=PriorityLevel.NORMAL)

    task_repo.persist(task)

    from memory.core.task_memory import LocalTask

    local_repo.add(LocalTask.create(text="local only", session_id="session-1"))

    assert task_repo.get(task.task_id) == task
    recent = task_repo.recent(limit=10)
    assert len(recent) == 1
    assert recent[0] == task


def test_local_task_and_note_tables_are_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    LocalTaskRepository(db_path)
    NoteRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('tasks', 'notes')"
            ).fetchall()
        }

    assert tables == {"tasks", "notes"}


def test_execution_audit_repository_persists_recent_session_and_last_event(sandbox_tmp_path: Path) -> None:
    from memory.core.execution_audit_memory import ExecutionAuditEvent

    db_path = sandbox_tmp_path / "memory.db"
    repo = ExecutionAuditRepository(db_path)
    first = ExecutionAuditEvent.create(
        session_id="session-1",
        proposal_id="proposal-1",
        event_type="proposal_created",
        action_type="application.launch",
        target="notepad",
        resolved_command="notepad",
        risk_level="low",
        requires_confirmation=True,
        confirmed=False,
        success=None,
        created_at=datetime(2026, 5, 4, 10, 0, 0, tzinfo=UTC),
    )
    second = ExecutionAuditEvent.create(
        session_id="session-2",
        proposal_id="proposal-2",
        event_type="execution_succeeded",
        action_type="application.launch",
        target="chrome",
        resolved_command="chrome",
        risk_level="low",
        requires_confirmation=True,
        confirmed=True,
        success=True,
        created_at=datetime(2026, 5, 4, 10, 0, 5, tzinfo=UTC),
    )

    repo.record_event(first)
    repo.record_event(second)

    recent = repo.get_recent_events(limit=20)
    session_events = repo.get_events_by_session("session-1", limit=20)
    last = repo.get_last_event()
    assert [event.event_type for event in recent] == ["execution_succeeded", "proposal_created"]
    assert [event.session_id for event in session_events] == ["session-1"]
    assert last is not None
    assert last.event_type == "execution_succeeded"


def test_execution_audit_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    ExecutionAuditRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'execution_audit_log'"
        ).fetchone()

    assert row == ("execution_audit_log",)


def test_project_repository_saves_selects_and_lists(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    repo = ProjectRepository(db_path)

    first = repo.save(name="leo", path=str(sandbox_tmp_path / "leo"))
    second = repo.save(name="sentra", path=str(sandbox_tmp_path / "sentra"))
    selected = repo.select("leo")
    current = repo.get_current()
    projects = repo.list_projects()

    assert first.name == "leo"
    assert second.name == "sentra"
    assert selected is not None
    assert current is not None
    assert current.name == "leo"
    assert [project.name for project in projects] == ["leo", "sentra"]


def test_project_workspace_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    ProjectRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'project_workspaces'"
        ).fetchone()

    assert row == ("project_workspaces",)


def test_workflow_repository_persists_and_deletes(sandbox_tmp_path: Path) -> None:
    from memory.core.workflow_memory import WorkflowRecord, WorkflowStep

    db_path = sandbox_tmp_path / "memory.db"
    repo = WorkflowRepository(db_path)
    workflow = WorkflowRecord.create(
        name="status check",
        description="Inspect runtime state",
        steps=[WorkflowStep(type="inspect_project", parameters={"scope": "current"}, description="Inspect project")],
        associated_project_id="project-1",
        tags=("system",),
    )

    repo.create(workflow)
    loaded = repo.get(workflow.workflow_id)
    listed = repo.list_workflows()
    deleted = repo.delete(workflow.workflow_id)

    assert loaded is not None
    assert loaded.associated_project_id == "project-1"
    assert len(listed) == 1
    assert deleted is True


def test_workflow_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    WorkflowRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'workflows'"
        ).fetchone()

    assert row == ("workflows",)


def test_session_profile_repository_persists_and_deletes(sandbox_tmp_path: Path) -> None:
    from memory.core.session_profile_memory import SessionProfileRecord, SessionProfileApp, SessionProfileContextItem

    db_path = sandbox_tmp_path / "memory.db"
    repo = SessionProfileRepository(db_path)
    profile = SessionProfileRecord.create(
        name="coding session",
        description="Prepare coding work.",
        apps=[SessionProfileApp(app_alias="editor", purpose="Edit code later.", requires_confirmation=True)],
        context_items=[SessionProfileContextItem(type="project_brief", description="Review project brief.", parameters={})],
        associated_project_id="project-1",
        tags=("coding",),
    )

    repo.create(profile)
    loaded = repo.get(profile.profile_id)
    listed = repo.list_profiles()
    deleted = repo.delete(profile.profile_id)

    assert loaded is not None
    assert loaded.associated_project_id == "project-1"
    assert len(listed) == 1
    assert deleted is True


def test_session_profile_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    SessionProfileRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'session_profiles'"
        ).fetchone()

    assert row == ("session_profiles",)


def test_preference_repository_sets_updates_gets_lists_and_deletes(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    repo = PreferenceRepository(db_path)

    from memory.core.preference_memory import PreferenceRecord

    created = PreferenceRecord.create(
        category="app",
        key="preferred_editor",
        value="vscode",
        description="Editor for coding sessions",
    )
    stored = repo.set(created)
    loaded = repo.get("app", "preferred_editor")
    assert loaded is not None
    assert loaded.preference_id == stored.preference_id
    assert loaded.value == "vscode"

    updated = stored.updated(value={"name": "vscode", "profile": "python"}, description="Updated")
    saved_update = repo.set(updated)
    loaded_after_update = repo.get("app", "preferred_editor")
    listed = repo.list_preferences()
    filtered = repo.list_preferences("app")
    deleted = repo.delete(saved_update.preference_id)

    assert loaded_after_update is not None
    assert loaded_after_update.preference_id == stored.preference_id
    assert loaded_after_update.created_at == stored.created_at
    assert loaded_after_update.updated_at >= stored.updated_at
    assert loaded_after_update.value == {"name": "vscode", "profile": "python"}
    assert loaded_after_update.description == "Updated"
    assert len(listed) == 1
    assert len(filtered) == 1
    assert deleted is True
    assert repo.get("app", "preferred_editor") is None


def test_preference_repository_category_filtering_and_unique_key_updates(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    repo = PreferenceRepository(db_path)

    from memory.core.preference_memory import PreferenceRecord

    app_preference = repo.set(
        PreferenceRecord.create(
            category="app",
            key="preferred_editor",
            value="vscode",
        )
    )
    repo.set(
        PreferenceRecord.create(
            category="workflow",
            key="default_workflow",
            value="coding-session",
        )
    )
    duplicate_key_update = repo.set(
        app_preference.updated(value="cursor")
    )

    app_preferences = repo.list_preferences("app")
    all_preferences = repo.list_preferences()

    assert len(app_preferences) == 1
    assert app_preferences[0].preference_id == app_preference.preference_id
    assert app_preferences[0].value == "cursor"
    assert duplicate_key_update.preference_id == app_preference.preference_id
    assert len(all_preferences) == 2


def test_preference_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    PreferenceRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'preferences'"
        ).fetchone()

    assert row == ("preferences",)


def test_project_memory_service_adds_lists_gets_and_deletes(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    project_repo = ProjectRepository(db_path)
    workspace = project_repo.save(name="leo", path=str(sandbox_tmp_path / "leo"))
    memory_repo = ProjectMemoryRepository(db_path)

    from memory.core.project_memory_records import ProjectScopedMemory

    service = ProjectScopedMemory(memory_repo, project_repo)
    created = service.add_project_memory(
        workspace.id,
        "goal",
        "release_goal",
        "Ship the assistant memory layer safely.",
        tags=("milestone", "phase-7"),
    )
    listed = service.list_project_memories(workspace.id)
    loaded = service.get_project_memory(created.project_memory_id)
    deleted = service.delete_project_memory(created.project_memory_id)

    assert created.project_id == workspace.id
    assert created.memory_type == "goal"
    assert created.tags == ("milestone", "phase-7")
    assert len(listed) == 1
    assert loaded == created
    assert deleted is True
    assert service.get_project_memory(created.project_memory_id) is None


def test_project_memory_service_filters_types_and_requires_existing_project(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    project_repo = ProjectRepository(db_path)
    workspace = project_repo.save(name="leo", path=str(sandbox_tmp_path / "leo"))
    memory_repo = ProjectMemoryRepository(db_path)

    from memory.core.project_memory_records import ProjectScopedMemory

    service = ProjectScopedMemory(memory_repo, project_repo)
    service.add_project_memory(workspace.id, "goal", "direction", "Build safely.")
    service.add_project_memory(workspace.id, "issue", "bug_42", "Tests are flaky.")

    issues = service.list_project_memories(workspace.id, "issue")
    goals = service.list_project_memories(workspace.id, "goal")

    assert len(issues) == 1
    assert issues[0].memory_type == "issue"
    assert len(goals) == 1
    assert goals[0].memory_type == "goal"

    try:
        service.add_project_memory("missing-project", "note", "title", "content")
    except ValueError as error:
        assert str(error) == "Project ID does not exist."
    else:
        raise AssertionError("Expected missing project to be rejected.")


def test_project_memory_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    ProjectMemoryRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'project_memories'"
        ).fetchone()

    assert row == ("project_memories",)


def test_workflow_pattern_repository_records_updates_filters_and_deletes(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    repo = WorkflowPatternRepository(db_path)

    from memory.core.workflow_pattern_memory import WorkflowPatternMemory

    memory = WorkflowPatternMemory(repo)
    first = memory.record_workflow_result("workflow-1", "coding-session", "project-1", "completed_with_skips", 2)
    second = memory.record_workflow_result("workflow-1", "coding-session", "project-1", "failed", 1)
    third = memory.record_workflow_result("workflow-2", "triage", None, "completed", 0)

    loaded = memory.get_workflow_pattern(second.pattern_id)
    project_patterns = memory.list_workflow_patterns("project-1")
    all_patterns = memory.list_workflow_patterns()
    deleted = memory.delete_workflow_pattern(second.pattern_id)

    assert first.pattern_id == second.pattern_id
    assert loaded is not None
    assert loaded.usage_count == 2
    assert loaded.success_count == 1
    assert loaded.failure_count == 1
    assert loaded.skipped_step_count == 3
    assert len(project_patterns) == 1
    assert project_patterns[0].workflow_id == "workflow-1"
    assert len(all_patterns) == 2
    assert third.workflow_id == "workflow-2"
    assert deleted is True
    assert memory.get_workflow_pattern(second.pattern_id) is None


def test_workflow_pattern_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    WorkflowPatternRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'workflow_patterns'"
        ).fetchone()

    assert row == ("workflow_patterns",)


def test_routine_repository_persists_and_deletes(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    repo = RoutineRepository(db_path)

    from memory.core.routine_memory import RoutineMemory

    memory = RoutineMemory(repo)
    routine = memory.create_routine(
        name="daily review",
        description="Review safe local state.",
        steps=[
            {
                "command": "/project brief",
                "description": "Review current project brief.",
                "requires_confirmation": False,
            },
            {
                "command": "/check all",
                "description": "Run combined manual checks.",
                "requires_confirmation": False,
            },
        ],
        tags=("review",),
    )

    loaded = memory.get_routine(routine.routine_id)
    listed = memory.list_routines()
    deleted = memory.delete_routine(routine.routine_id)

    assert loaded is not None
    assert loaded.name == "daily review"
    assert len(loaded.steps) == 2
    assert len(listed) == 1
    assert deleted is True
    assert memory.get_routine(routine.routine_id) is None


def test_routine_repository_rejects_unsafe_and_shell_like_commands(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    repo = RoutineRepository(db_path)

    from memory.core.routine_memory import RoutineMemory

    memory = RoutineMemory(repo)

    try:
        memory.create_routine(
            name="unsafe",
            description="Should fail.",
            steps=[
                {
                    "command": "/open vscode",
                    "description": "Not allowlisted.",
                    "requires_confirmation": True,
                }
            ],
        )
    except ValueError as error:
        assert str(error) == "Routine command is not allowlisted."
    else:
        raise AssertionError("Expected non-allowlisted command to be rejected.")

    try:
        memory.create_routine(
            name="shell",
            description="Should fail.",
            steps=[
                {
                    "command": "/check all && rm -rf /",
                    "description": "Shell-like chaining.",
                    "requires_confirmation": False,
                }
            ],
        )
    except ValueError as error:
        assert str(error) == "Routine command is not allowed."
    else:
        raise AssertionError("Expected shell-like command to be rejected.")


def test_routine_table_is_created(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "memory.db"
    RoutineRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'routines'"
        ).fetchone()

    assert row == ("routines",)
