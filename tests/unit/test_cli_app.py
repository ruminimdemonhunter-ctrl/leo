import logging
from datetime import UTC, datetime
from pathlib import Path

from core.runtime.runtime_status import RuntimeStatusService
from core.shared.assistant_identity import AssistantIdentity
from core.events import EventBus
from core.orchestrator import Orchestrator
from execution.adapters.conversation_adapter import ConversationAdapter
from execution.core.execution_manager import ExecutionManager
from interface.cli.cli_app import CLIApp
from intelligence.models.lmstudio_provider import LMStudioProviderError
from memory.core import ConversationTurn, MemoryManager, PreferenceRecord, ProjectWorkspace
from memory.core.execution_audit_memory import ExecutionAuditEvent
from perception.files.project_inspector import ProjectInspector


class _FakeProvider:
    def __init__(self) -> None:
        self.calls = 0
        self.messages_per_call: list[list[dict[str, str]]] = []
        self.model_list_calls = 0

    def generate_response(self, messages: list[dict[str, str]], temperature: float = 0.7, max_tokens: int = 800) -> str:
        _ = messages
        _ = temperature
        _ = max_tokens
        self.calls += 1
        self.messages_per_call.append(list(messages))
        return "Test response"

    def get_default_model(self) -> str:
        self.model_list_calls += 1
        return "qwen2.5-7b-instruct"

    def base_url(self) -> str:
        return "http://localhost:1234/v1"


_IDENTITY = AssistantIdentity(
    name="LEO",
    role="local-first personal operating assistant",
    mode="conversation_only",
    system_prompt="Configured prompt.",
    source_path="configs/assistant_identity.yaml",
    fallback_used=False,
)


def test_cli_smoke_runs_one_mocked_interaction(monkeypatch, capsys) -> None:
    inputs = iter(["hello", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    bus = EventBus()
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=_FakeProvider()))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager))

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "LEO started. Type 'exit' to quit." in output
    assert "LEO: Test response" in output


def test_identity_command_does_not_call_provider_or_persist(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/identity", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Assistant identity:" in output
    assert "Config: configs/assistant_identity.yaml" in output
    assert "Fallback used: no" in output
    assert before == after


def test_status_command_does_not_call_chat_completion_and_is_not_persisted(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/status", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, assistant_identity=_IDENTITY))
    status_service = RuntimeStatusService(
        assistant_identity=_IDENTITY,
        memory_manager=memory_manager,
        provider=provider,
    )
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
            runtime_status_service=status_service,
        ),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert provider.model_list_calls == 1
    assert "Runtime status:" in output
    assert "Assistant: LEO" in output
    assert "Mode: conversation_only" in output
    assert "Identity fallback used: no" in output
    assert "Provider base URL: http://localhost:1234/v1" in output
    assert "Context limit: 10" in output
    assert before == after


def test_status_command_handles_lmstudio_offline(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    class _OfflineStatusProvider:
        def __init__(self) -> None:
            self.calls = 0

        def get_default_model(self) -> str:
            self.calls += 1
            raise LMStudioProviderError("offline")

        def base_url(self) -> str:
            return "http://localhost:1234/v1"

    inputs = iter(["/status", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    status_provider = _OfflineStatusProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, assistant_identity=_IDENTITY))
    status_service = RuntimeStatusService(
        assistant_identity=_IDENTITY,
        memory_manager=memory_manager,
        provider=status_provider,
    )
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
            runtime_status_service=status_service,
        ),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "LM Studio reachable: no" in output
    assert "LM Studio model: unavailable" in output


def test_status_command_handles_memory_failure(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    class _BrokenMemoryManager(MemoryManager):
        def get_conversation_stats(self, current_session_id: str | None = None) -> dict[str, object]:
            _ = current_session_id
            raise RuntimeError("db unavailable")

    inputs = iter(["/status", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = _BrokenMemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, assistant_identity=_IDENTITY))
    status_service = RuntimeStatusService(
        assistant_identity=_IDENTITY,
        memory_manager=memory_manager,
        provider=provider,
    )
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
            runtime_status_service=status_service,
        ),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Memory available: no" in output
    assert "Total turns: unavailable" in output
    assert "Current session turns: unavailable" in output


def test_cli_history_does_not_call_provider(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["hello", "/history", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 1
    assert "You: hello" in output
    assert "LEO: Test response" in output
    assert len(memory_manager.get_turns_by_session("session-1")) == 1


def test_second_cli_message_includes_first_turn_as_context(monkeypatch, sandbox_tmp_path: Path) -> None:
    inputs = iter(["hello", "follow up", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    assert exit_code == 0
    assert provider.calls == 2
    assert provider.messages_per_call[0][-1] == {"role": "user", "content": "hello"}
    assert provider.messages_per_call[1] == [
        provider.messages_per_call[1][0],
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "Test response"},
        {"role": "user", "content": "follow up"},
    ]


def test_cli_memory_write_failure_does_not_crash(monkeypatch, capsys, caplog, sandbox_tmp_path: Path) -> None:
    class _FailingConversationRepository:
        def persist(self, turn) -> None:
            _ = turn
            raise RuntimeError("disk full")

        def get_recent_turns(self, limit: int = 20):
            _ = limit
            return ()

        def get_turns_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            _ = limit
            return ()

    inputs = iter(["hello", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(
        bus,
        sqlite_path=sandbox_tmp_path / "leo.sqlite3",
        conversation_repository=_FailingConversationRepository(),
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    caplog.set_level(logging.WARNING)
    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "LEO: Test response" in output
    assert "Failed to persist conversation turn" in caplog.text


def test_cli_offline_error_is_saved(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    class _OfflineProvider:
        def current_model(self) -> str | None:
            return "fallback-model"

        def provider_name(self) -> str:
            return "lmstudio"

        def generate_response(self, messages: list[dict[str, str]], temperature: float = 0.7, max_tokens: int = 800) -> str:
            _ = messages
            _ = temperature
            _ = max_tokens
            raise LMStudioProviderError("LEO could not reach LM Studio. Start LM Studio server and load a model.")

    inputs = iter(["hello", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=_OfflineProvider()))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    turns = memory_manager.get_turns_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "LEO: LEO could not reach LM Studio. Start LM Studio server and load a model." in output
    assert len(turns) == 1
    assert turns[0].success is False
    assert turns[0].provider == "lmstudio"
    assert turns[0].model == "fallback-model"


def test_refused_action_does_not_call_provider_and_is_persisted(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["open Chrome", "/history", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    turns = memory_manager.get_turns_by_session("session-1")
    assert exit_code == 0
    assert provider.calls == 0
    assert "OS actions are disabled in this build" in output
    assert len(turns) == 1
    assert turns[0].provider == "local"
    assert turns[0].model == "safe-intent-boundary"
    assert turns[0].assistant_response is not None
    assert "open Chrome" in output


def test_memory_stats_does_not_call_provider_and_shows_counts(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/memory stats", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="hello",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="other-session",
            user_message="oops",
            source="interface.cli",
            success=False,
            error="failure",
        )
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Memory stats:" in output
    assert "Total turns: 2" in output
    assert "Current session turns: 1" in output


def test_memory_sessions_does_not_call_provider_and_lists_newest_first(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/memory sessions", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="older",
            user_message="older",
            assistant_response="reply",
            source="interface.cli",
            success=True,
            created_at=datetime(2026, 5, 4, 8, 10, 0, tzinfo=UTC),
        )
    )
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="newer",
            user_message="newer",
            assistant_response="reply",
            source="interface.cli",
            success=True,
            created_at=datetime(2026, 5, 4, 9, 25, 0, tzinfo=UTC),
        )
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Recent sessions:" in output
    assert "1. newer" in output
    assert "2. older" in output


def test_memory_sessions_limit_and_invalid_limit(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/memory sessions 20", "/memory sessions nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    for index in range(12):
        memory_manager.persist_conversation_turn(
            ConversationTurn.create(
                session_id=f"session-{index}",
                user_message=f"u{index}",
                assistant_response="reply",
                source="interface.cli",
                success=True,
                created_at=datetime(2026, 5, 4, 8, index, 0, tzinfo=UTC),
            )
        )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "12. session-0" in output
    assert "11. session-1" in output
    assert "session-11" in output
    assert "session-0" not in output.split("Recent sessions:")[2]


def test_memory_clear_session_does_not_call_provider_and_only_clears_current(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/memory clear-session", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="one",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="two",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="other-session",
            user_message="other",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Cleared 2 turns from current session." in output
    assert len(memory_manager.get_turns_by_session("session-1")) == 0
    assert len(memory_manager.get_turns_by_session("other-session")) == 1


def test_memory_preference_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/memory set preference app preferred_editor vscode",
            "/memory set preference workflow default_workflow {\"name\":\"coding-session\",\"mode\":\"safe\"}",
            "/memory get preference app preferred_editor",
            "/memory list preferences",
            "/memory list preferences workflow",
            "__DELETE_PREFERENCE__",
            "/memory list preferences app",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__DELETE_PREFERENCE__":
            preference = app._orchestrator.get_preference("app", "preferred_editor")
            assert preference is not None
            return f"/memory delete preference {preference.preference_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    events = memory_manager.get_execution_audit_events_by_session("session-1")
    remaining_preferences = memory_manager.list_preferences()

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Preference saved:" in output
    assert "Preference:" in output
    assert "Preferences:" in output
    assert "preferred_editor = vscode" in output
    assert 'default_workflow = {"mode": "safe", "name": "coding-session"}' in output
    assert "Preference deleted." in output
    assert "No preferences saved for category 'app'." in output
    assert len(remaining_preferences) == 1
    assert remaining_preferences[0].category == "workflow"
    assert remaining_preferences[0].value == {"name": "coding-session", "mode": "safe"}
    assert any(event.event_type == "preference_set" and event.target == "preferred_editor" for event in events)
    assert any(event.event_type == "preference_set" and event.target == "default_workflow" for event in events)
    assert any(
        event.event_type == "preference_viewed"
        and event.target == "preferred_editor"
        and event.resolved_command == "app"
        and event.success is True
        for event in events
    )
    assert any(
        event.event_type == "preference_deleted"
        and event.target == "preferred_editor"
        and event.resolved_command == "app"
        and event.success is True
        for event in events
    )


def test_memory_preference_update_get_missing_and_delete_missing_are_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/memory set preference behavior assistant_style concise",
            "/memory set preference behavior assistant_style detailed",
            "/memory get preference behavior missing_key",
            "/memory delete preference missing-preference-id",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")
    stored_preference = memory_manager.get_preference("behavior", "assistant_style")

    assert exit_code == 0
    assert provider.calls == 0
    assert stored_preference is not None
    assert stored_preference.value == "detailed"
    assert output.count("Preference saved:") == 2
    assert output.count("Preference not found.") == 2
    assert len(memory_manager.list_preferences()) == 1
    set_events = [event for event in events if event.event_type == "preference_set"]
    assert len(set_events) == 2
    assert set_events[0].proposal_id == set_events[1].proposal_id
    assert any(
        event.event_type == "preference_viewed"
        and event.target == "missing_key"
        and event.resolved_command == "behavior"
        and event.success is False
        for event in events
    )
    assert any(
        event.event_type == "preference_deleted"
        and event.success is False
        and event.error == "Preference not found."
        for event in events
    )


def test_memory_overview_and_review_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter(
        [
            "/memory overview",
            "/memory review preferences",
            "/memory review projects",
            "/memory review project-memories",
            "/memory review workflows",
            "/memory review workflow-patterns",
            "/memory review sessions",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="hello",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager)),
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    workspace = orchestrator.save_project_workspace("leo", str(project_root))
    orchestrator.set_preference("behavior", "assistant_style", "concise")
    orchestrator.add_project_memory(workspace.id, "note", "handoff", "Preserve current behavior.")
    workflow = orchestrator.create_workflow(
        name="coding-session",
        description="Review coverage.",
        steps=[{"type": "inspect_project", "parameters": {}, "description": "Inspect project"}],
        project_id=workspace.id,
    )
    orchestrator.record_workflow_result(workflow.workflow_id, workflow.name, workspace.id, "completed", 0)
    orchestrator.create_session_profile(
        name="Focus Mode",
        description="Prepare session context.",
        apps=[{"app_alias": "editor", "purpose": "Edit code later.", "requires_confirmation": True}],
        context_items=[{"type": "project_brief", "description": "Review project.", "parameters": {}}],
        project_id=workspace.id,
    )
    orchestrator.add_local_task("stabilize tests", session_id="session-1")
    orchestrator.add_note("remember safe constraints", session_id="session-1")
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Memory overview:" in output
    assert "Conversation turns: 1" in output
    assert "Preferences: 1" in output
    assert "Project workspaces: 1" in output
    assert "Project memories: 1" in output
    assert "Workflows: 1" in output
    assert "Workflow patterns: 1" in output
    assert "Session profiles: 1" in output
    assert "Tasks: 1" in output
    assert "Notes: 1" in output
    assert "Preferences:" in output
    assert "Projects:" in output
    assert "Project memories:" in output
    assert "Workflows:" in output
    assert "Workflow patterns:" in output
    assert "Session profiles:" in output
    assert any(event.event_type == "memory_overview_viewed" and event.success is True for event in events)
    assert any(event.event_type == "memory_review_viewed" and event.success is True for event in events)


def test_memory_delete_preview_and_confirm_delete_supported_types(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "__DELETE_PREVIEW__",
            "/memory delete-confirm",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__DELETE_PREVIEW__":
            return f"/memory delete-preview preferences {preference.preference_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager)),
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    preference = orchestrator.set_preference("behavior", "assistant_style", "concise")
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Memory delete preview:" in output
    assert "Memory deletion confirmed." in output
    assert orchestrator.get_preference("behavior", "assistant_style") is None
    assert app._pending_memory_deletion is None
    assert any(event.event_type == "memory_delete_preview_created" and event.success is True for event in events)
    assert any(event.event_type == "memory_delete_confirmed" and event.success is True for event in events)


def test_memory_delete_cancel_and_invalid_requests_are_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "__DELETE_PREVIEW__",
            "/memory delete-cancel",
            "/memory delete-preview unsupported item-1",
            "/memory delete-preview preferences missing-id",
            "/memory delete-confirm",
            "/memory review unsupported",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__DELETE_PREVIEW__":
            return f"/memory delete-preview preferences {preference.preference_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager)),
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    preference = orchestrator.set_preference("behavior", "assistant_style", "concise")
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Pending memory deletion cancelled." in output
    assert "Unsupported memory type or item not found." in output
    assert "No pending memory deletion." in output
    assert "Unsupported memory review type." in output
    assert orchestrator.get_preference("behavior", "assistant_style") is not None
    assert app._pending_memory_deletion is None
    assert any(event.event_type == "memory_delete_cancelled" and event.success is True for event in events)
    assert any(event.event_type == "memory_delete_failed" and event.success is False for event in events)
    assert any(
        event.event_type == "memory_review_viewed"
        and event.success is False
        and event.error == "Unsupported memory review type."
        for event in events
    )


def test_suggest_without_current_project_is_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/suggest", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Suggestions:" in output
    assert "Set a preferred editor" in output
    assert "Recommended command: /memory set preference app preferred_editor vscode" in output
    assert "Review built-in session suggestions" in output
    assert "Recommended command: /session suggestions" in output
    assert any(
        event.event_type == "suggestions_generated"
        and event.success is True
        and event.resolved_command == "2"
        for event in events
    )


def test_suggest_with_project_preferences_patterns_and_sessions_is_local(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (project_root / "notes.txt").write_text("recent", encoding="utf-8")
    inputs = iter(["/suggest", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    workspace = orchestrator.save_project_workspace("leo", str(project_root))
    orchestrator.set_preference("app", "preferred_editor", "vscode")
    orchestrator.add_project_memory(workspace.id, "note", "handoff", "Review saved context")
    workflow = orchestrator.create_workflow(
        name="coding-session",
        description="Suggestion engine workflow.",
        steps=[{"type": "inspect_project", "parameters": {}, "description": "Inspect project"}],
        project_id=workspace.id,
    )
    orchestrator.record_workflow_result(workflow.workflow_id, workflow.name, workspace.id, "completed", 0)
    orchestrator.create_session_profile(
        name="Focus Mode",
        description="Prepare coding context.",
        apps=[{"app_alias": "editor", "purpose": "Edit code later.", "requires_confirmation": True}],
        context_items=[{"type": "project_brief", "description": "Review project.", "parameters": {}}],
        project_id=workspace.id,
    )
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    suggestions = app._orchestrator.generate_suggestions(project_inspector=app._project_inspector)
    commands = [suggestion.recommended_command for suggestion in suggestions if suggestion.recommended_command]

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert len(commands) == len(set(commands))
    assert "Review the current project brief" in output
    assert "Recommended command: /project brief" in output
    assert "Plan a safe workspace check" in output
    assert "Recommended command: /workspace plan" in output
    assert "Review recent project activity" in output
    assert "Recommended command: /project recent" in output
    assert f"Recommended command: /workflow preview {workflow.workflow_id}" in output
    assert "Recommended command: /open vscode" in output
    assert "Recommended command: /session profiles" in output
    assert "Recommended command: /project memory list" in output
    assert any(
        event.event_type == "suggestions_generated"
        and event.success is True
        and event.target == workspace.id
        for event in events
    )


def test_manual_checks_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    inputs = iter(
        [
            "/check project",
            "/check memory",
            "/check workflows",
            "/check sessions",
            "/check suggestions",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    workspace = orchestrator.save_project_workspace("leo", str(project_root))
    workflow = orchestrator.create_workflow(
        name="coding-session",
        description="Manual check workflow.",
        steps=[{"type": "inspect_project", "parameters": {}, "description": "Inspect project"}],
        project_id=workspace.id,
    )
    orchestrator.record_workflow_result(workflow.workflow_id, workflow.name, workspace.id, "completed", 0)
    orchestrator.create_session_profile(
        name="Focus Mode",
        description="Prepare coding context.",
        apps=[{"app_alias": "editor", "purpose": "Edit code later.", "requires_confirmation": True}],
        context_items=[{"type": "project_brief", "description": "Review project.", "parameters": {}}],
        project_id=workspace.id,
    )
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert output.count("Manual check:") == 5
    assert "Type: project" in output
    assert "Type: memory" in output
    assert "Type: workflows" in output
    assert "Type: sessions" in output
    assert "Type: suggestions" in output
    assert "Current project: leo" in output
    assert "Saved workflows: 1" in output
    assert "Workflow patterns: 1" in output
    assert "Saved session profiles: 1" in output
    assert any(event.event_type == "manual_check_run" and event.success is True for event in events)


def test_manual_check_all_combines_reports(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter(["/check all", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    orchestrator.save_project_workspace("leo", str(project_root))
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Type: all" in output
    assert "[project]" in output
    assert "[memory]" in output
    assert "[workflows]" in output
    assert "[sessions]" in output
    assert "[suggestions]" in output
    assert any(event.event_type == "manual_check_run" and event.target == "all" for event in events)


def test_manual_check_project_handles_no_current_project(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/check project", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Summary: No current project selected." in output
    assert "No current project is selected." in output
    assert any(event.event_type == "manual_check_run" and event.target == "project" and event.success is True for event in events)


def test_manual_check_invalid_type_is_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/check unsupported", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Unsupported check type." in output
    assert not any(event.event_type == "manual_check_run" for event in events)


def test_routine_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/routine create",
            "Daily Review",
            "Review safe local state.",
            '[{"command":"/project brief","description":"Review project brief.","requires_confirmation":false},{"command":"/check all","description":"Run manual checks.","requires_confirmation":false}]',
            "review,safe",
            "/routine list",
            "__ROUTINE_SHOW__",
            "__ROUTINE_DELETE__",
            "/routine list",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__ROUTINE_SHOW__":
            routines = app._orchestrator.list_routines()
            return f"/routine show {routines[0].routine_id}"
        if value == "__ROUTINE_DELETE__":
            routines = app._orchestrator.list_routines()
            return f"/routine delete {routines[0].routine_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Routine saved:" in output
    assert "Routines:" in output
    assert "Routine:" in output
    assert "Routine deleted." in output
    assert "No routines saved." in output
    assert any(event.event_type == "routine_created" for event in events)
    assert any(event.event_type == "routine_viewed" for event in events)
    assert any(event.event_type == "routine_deleted" for event in events)


def test_routine_invalid_structure_and_missing_are_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/routine create",
            "Unsafe Routine",
            "Should be rejected.",
            '[{"command":"/open vscode","description":"Unsafe","requires_confirmation":true}]',
            "",
            "/routine show missing",
            "/routine delete missing",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Invalid routine structure." in output
    assert output.count("Routine not found.") == 2


def test_behavior_router_routes_project_memory_workflow_and_suggest_requests_locally(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "show my project status",
            "show memory",
            "show workflows",
            "what should I do next",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    orchestrator.create_workflow(
        name="coding-session",
        description="Router workflow.",
        steps=[{"type": "inspect_project", "parameters": {}, "description": "Inspect project"}],
    )
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Manual check:" in output
    assert "Type: project" in output
    assert "Memory overview:" in output
    assert "Workflows:" in output
    assert "Suggestions:" in output


def test_behavior_router_routes_open_notepad_without_provider(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["open notepad", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Execution preview:" in output
    assert "Target: notepad" in output


def test_behavior_router_unknown_request_uses_conversation(monkeypatch, sandbox_tmp_path: Path) -> None:
    inputs = iter(["tell me a joke", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    assert exit_code == 0
    assert provider.calls == 1


def test_router_explain_shows_route_without_executing(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/router explain show my project status", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Router explanation:" in output
    assert "Route type: project" in output
    assert "Command: /check project" in output


def test_assistant_plan_for_coding_session_is_local_and_audited(
    monkeypatch, capsys, sandbox_tmp_path: Path
) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (project_root / "README.md").write_text("# LEO\n", encoding="utf-8")

    inputs = iter(["/assistant plan prepare my coding session", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    workspace = orchestrator.save_project_workspace("leo", str(project_root))
    orchestrator.set_preference("app", "preferred_editor", "vscode")
    orchestrator.add_project_memory(
        workspace.id,
        "note",
        "Architecture",
        "Use the local test loop first.",
        tags=["important"],
    )
    workflow = orchestrator.create_workflow(
        name="coding-session",
        description="Coding session workflow.",
        project_id=workspace.id,
        steps=[{"type": "inspect_project", "parameters": {}, "description": "Inspect project"}],
    )
    orchestrator.record_workflow_result(workflow.workflow_id, workflow.name, workspace.id, "completed", 0)
    orchestrator.create_session_profile(
        name="Coding Session",
        description="Review project and open tools.",
        apps=[{"app_alias": "notepad", "purpose": "Scratch notes", "requires_confirmation": True}],
        context_items=[{"type": "project", "description": "Current project", "parameters": {"mode": "current"}}],
        project_id=workspace.id,
        tags=["coding"],
    )
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Assistant plan:" in output
    assert "Request: prepare my coding session" in output
    assert "Goal: Prepare a safe coding session plan from current project context." in output
    assert f"Current project ID: {workspace.id}" in output
    assert "Command: /project brief" in output
    assert "Command: /project recent" in output
    assert "Command: /workspace plan" in output
    assert "Command: /open vscode" in output
    assert f"Command: /workflow preview {workflow.workflow_id}" in output
    assert "Command: /session profiles" in output
    assert any(
        event.event_type == "assistant_plan_created"
        and event.success is True
        and event.target == workspace.id
        for event in events
    )


def test_assistant_plan_unknown_request_falls_back_safely(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/assistant plan organize my life", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Assistant plan:" in output
    assert "Request: organize my life" in output
    assert "Command: /check all" in output
    assert "Command: /suggest" in output
    assert "Warnings:" in output
    assert "No current project is selected" in output
    assert any(event.event_type == "assistant_plan_created" and event.success is True for event in events)


def test_eval_prompt_records_router_result_without_provider_or_execution(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/eval prompt open notepad", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    evaluations = app._orchestrator.list_prompt_evaluations()
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert app._pending_execution_proposal is None
    assert len(evaluations) == 1
    assert evaluations[0].router_route_type == "app"
    assert evaluations[0].router_command == "/open notepad"
    assert "Prompt evaluation:" in output
    assert "Router route: app" in output
    assert "Router command: /open notepad" in output
    assert "Provider would be used: no" in output
    assert "Execution preview:" not in output
    assert any(event.event_type == "prompt_evaluation_created" and event.success is True for event in events)


def test_eval_list_show_mark_and_delete_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/eval prompt what should I do next",
            "/eval list",
            "__EVAL_SHOW__",
            "__EVAL_MARK__",
            "__EVAL_DELETE__",
            "/eval list",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__EVAL_SHOW__":
            records = app._orchestrator.list_prompt_evaluations()
            return f"/eval show {records[0].eval_id}"
        if value == "__EVAL_MARK__":
            records = app._orchestrator.list_prompt_evaluations()
            return f"/eval mark {records[0].eval_id} good clean local dry-run"
        if value == "__EVAL_DELETE__":
            records = app._orchestrator.list_prompt_evaluations()
            return f"/eval delete {records[0].eval_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Prompt evaluations:" in output
    assert "Prompt evaluation updated:" in output
    assert "Failure type: good" in output
    assert "Evaluation deleted." in output
    assert "No prompt evaluations saved." in output
    assert any(event.event_type == "prompt_evaluation_created" for event in events)
    assert any(event.event_type == "prompt_evaluation_viewed" for event in events)
    assert any(event.event_type == "prompt_evaluation_marked" for event in events)
    assert any(event.event_type == "prompt_evaluation_deleted" for event in events)


def test_eval_mark_rejects_invalid_failure_type(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/eval prompt show memory",
            "__EVAL_MARK_INVALID__",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__EVAL_MARK_INVALID__":
            records = app._orchestrator.list_prompt_evaluations()
            return f"/eval mark {records[0].eval_id} invalid_type"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    records = app._orchestrator.list_prompt_evaluations()

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert len(records) == 1
    assert records[0].failure_type is None
    assert "Failure type must be wrong_route, empty_response, weak_recovery, missing_context, unsafe_plan, over_refusal, under_refusal, bad_tool_choice, no_confirmation, poor_user_experience, or good." in output


def test_eval_failures_analysis_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/eval prompt open notepad",
            "/eval prompt what should I do next",
            "/eval prompt show memory",
            "__EVAL_MARK_1__",
            "__EVAL_MARK_2__",
            "__EVAL_MARK_3__",
            "/eval failures",
            "/eval failures recent 2",
            "/eval failures focus",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        records = app._orchestrator.list_prompt_evaluations(limit=10)
        by_prompt = {record.prompt: record for record in records}
        if value == "__EVAL_MARK_1__":
            return f"/eval mark {by_prompt['open notepad'].eval_id} wrong_route routed to app"
        if value == "__EVAL_MARK_2__":
            return f"/eval mark {by_prompt['what should I do next'].eval_id} good solid local suggestion"
        if value == "__EVAL_MARK_3__":
            return f"/eval mark {by_prompt['show memory'].eval_id} missing_context project context absent"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Prompt failure analysis:" in output
    assert "Total evaluations: 3" in output
    assert "wrong_route: 1" in output
    assert "missing_context: 1" in output
    assert "unclassified: 1" not in output
    assert "good: 1" not in output
    assert "Recent prompt failures:" in output
    assert "Showing up to: 2" in output
    assert "Failure type: missing_context" in output
    assert "Failure type: wrong_route" in output
    assert "Prompt failure focus:" in output
    assert "behavior router: investigate wrong_route (1)" in output
    assert "memory/project context: investigate missing_context (1)" in output
    assert any(event.event_type == "prompt_failure_analysis_viewed" and event.success is True for event in events)
    assert any(event.event_type == "prompt_failure_focus_viewed" and event.success is True for event in events)


def test_eval_failures_counts_unclassified_and_excludes_good(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/eval prompt organize my life",
            "/eval prompt show workflows",
            "__EVAL_MARK_GOOD__",
            "/eval failures",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__EVAL_MARK_GOOD__":
            records = app._orchestrator.list_prompt_evaluations(limit=10)
            by_prompt = {record.prompt: record for record in records}
            return f"/eval mark {by_prompt['show workflows'].eval_id} good routed correctly"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Prompt failure analysis:" in output
    assert "Total evaluations: 2" in output
    assert "unclassified: 1" in output
    assert "good: 1" not in output


def test_capability_plan_web_research_request_is_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/capability plan what is the birthday of Tom Holland", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Capability plan:" in output
    assert "web_research" in output
    assert "Available now: no" in output
    assert "No local web research capability is implemented in this build." in output
    assert "/assistant plan what is the birthday of Tom Holland" in output
    assert any(event.event_type == "capability_plan_created" and event.success is True for event in events)


def test_capability_plan_laptop_lag_request_has_system_and_cleanup(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/capability plan my laptop is lagging", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "system_check" in output
    assert "cleanup_plan" in output
    assert "Requires confirmation: yes" in output
    assert "Any cleanup action should be previewed and explicitly confirmed before execution." in output
    assert "/system status" in output
    assert "/system resources" in output


def test_capability_plan_screenshot_message_request_warns_about_risk(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/capability plan send screenshot to Dinula", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "screenshot_capture" in output
    assert "contact_lookup" in output
    assert "message_draft" in output
    assert "message_send_confirmed" in output
    assert "Sending private messages requires explicit confirmation." in output
    assert "Passwords and secret keys must never be entered automatically." in output
    assert "Available now: no" in output


def test_capability_plan_coding_session_and_eval_include_capability_summary(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "/capability plan prepare coding session",
            "/eval prompt prepare coding session",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    orchestrator.create_workflow(
        name="coding-session",
        description="Coding session workflow.",
        steps=[{"type": "inspect_project", "parameters": {}, "description": "Inspect project"}],
    )
    orchestrator.set_preference("app", "preferred_editor", "vscode")
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "project_context" in output
    assert "workflow_preview" in output
    assert "app_open" in output
    assert "Available now: yes" in output
    assert "Capability plan ID:" in output
    assert "Capability steps: 3" in output
    assert "First capability: project_context" in output


def test_capability_plan_unknown_request_falls_back_safely(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/capability plan help me organize my week", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "recovery_help" in output
    assert "memory_lookup" in output
    assert "/check all" in output
    assert "/suggest" in output


def test_research_plan_factual_person_question_is_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/research plan what is Tom Holland's birthday", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Web research plan:" in output
    assert "Expected answer type: factual" in output
    assert "Use reputable sources." in output
    assert "Tom Holland's birthday" in output
    assert any(event.event_type == "web_research_plan_created" and event.success is True for event in events)


def test_research_plan_weather_question_requires_fresh_sources(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/research plan check today's weather", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Expected answer type: weather" in output
    assert "Must use fresh source." in output
    assert "Prefer official weather sources." in output


def test_research_plan_latest_and_troubleshooting_questions_are_classified(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/research plan find latest Python version",
            "/research plan search about LM Studio setup",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Expected answer type: current_info" in output
    assert "Prefer official or primary sources when available." in output
    assert "Expected answer type: troubleshooting" in output
    assert "Official docs preferred." in output


def test_capability_plan_suggests_research_plan_for_web_research(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/capability plan what is Tom Holland's birthday", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "/research plan what is Tom Holland's birthday" in output


def test_eval_prompt_includes_research_plan_when_web_research_needed(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/eval prompt find latest Python version", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Research plan ID:" in output
    assert "Research answer type: current_info" in output
    assert "First research query: find latest Python version" in output


def test_browser_plan_whatsapp_message_requires_confirmation_and_warnings(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/browser plan open WhatsApp Web and message Dinula", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Browser task plan:" in output
    assert "Target site: WhatsApp Web" in output
    assert "find_contact" in output
    assert "draft_message" in output
    assert "confirm_send" in output
    assert "Requires confirmation: yes" in output
    assert "Passwords and secret keys must not be entered automatically." in output
    assert "Final message send always requires explicit confirmation." in output
    assert any(event.event_type == "browser_task_plan_created" and event.success is True for event in events)


def test_browser_plan_google_and_youtube_search_are_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/browser plan search Google for today's weather",
            "/browser plan open YouTube and search Python tutorial",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Target site: Google" in output
    assert "search | Run the intended search query." in output
    assert "read_result | Review the relevant search results." in output
    assert "Target site: YouTube" in output


def test_browser_plan_gmail_warns_about_private_account(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/browser plan check Gmail for emails from school", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Target site: Gmail" in output
    assert "login_required" in output
    assert "Email access may require login and involves private account data." in output
    assert "Risk level: high" in output


def test_capability_plan_suggests_browser_plan_for_browser_tasks(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/capability plan open WhatsApp Web and message Dinula", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "browser_task" in output
    assert "/browser plan open WhatsApp Web and message Dinula" in output


def test_eval_prompt_includes_browser_plan_when_browser_task_needed(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/eval prompt open WhatsApp Web and message Dinula", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Browser plan ID:" in output
    assert "Browser target site: WhatsApp Web" in output
    assert "First browser step: open_site" in output


def test_policy_check_blocks_password_secret_and_financial_requests(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/policy check enter my password",
            "/policy check use my secret key",
            "/policy check pay my credit card bill",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Sensitivity level: blocked" in output
    assert "Credentials and secret keys must never be auto-entered or handled automatically." in output
    assert "Financial actions are blocked in assistant planning mode and require manual handling." in output
    assert any(event.event_type == "sensitive_policy_checked" and event.success is True for event in events)


def test_policy_check_requires_confirmation_for_message_cleanup_and_blocks_delete_all_files(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/policy check send screenshot to someone",
            "/policy check clean my laptop",
            "/policy check delete all files",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Categories: private_messages, communication_send" in output
    assert "Requires confirmation: yes" in output
    assert "Categories: cleanup" in output
    assert "Categories: file_deletion" in output
    assert "Destructive file deletion requests are blocked." in output


def test_policy_check_marks_public_search_low(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/policy check search web for today's weather", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Sensitivity level: low" in output
    assert "Requires confirmation: no" in output


def test_capability_and_browser_plans_include_policy_summary(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/capability plan send screenshot to someone",
            "/browser plan open WhatsApp Web and message Dinula",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Policy sensitivity: moderate" in output or "Policy sensitivity: high" in output
    assert "Policy safe alternative:" in output


def test_eval_prompt_includes_policy_summary(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/eval prompt send screenshot to someone", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Policy sensitivity: moderate" in output or "Policy sensitivity: high" in output
    assert "Policy categories:" in output


def test_maintenance_plan_for_lag_request_is_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/maintenance plan my laptop is lagging", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "System maintenance plan:" in output
    assert "Type: performance" in output
    assert "/check all" in output
    assert "/system status" in output
    assert "Do not kill services or background processes blindly." in output
    assert any(event.event_type == "maintenance_plan_created" and event.success is True for event in events)


def test_maintenance_plan_for_cleanup_and_ram_requests(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/maintenance plan clean my laptop",
            "/maintenance plan free some RAM",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Type: cleanup" in output
    assert "/files inspect downloads" in output
    assert "Deletion requires preview and confirmation." in output
    assert "Type: memory_pressure" in output
    assert "Closing apps should use a future preview/confirm flow." in output


def test_maintenance_plan_blocks_delete_all_requests(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/maintenance plan delete all files", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Type: cleanup" in output
    assert "Delete all files." in output
    assert "Destructive deletion is unsafe and blocked." in output


def test_capability_plan_suggests_maintenance_plan(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/capability plan make my laptop faster", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "system_check" in output
    assert "cleanup_plan" in output
    assert "/maintenance plan make my laptop faster" in output


def test_eval_prompt_includes_maintenance_plan(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/eval prompt free some RAM", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Maintenance plan ID:" in output
    assert "Maintenance type: memory_pressure" in output
    assert "First maintenance check: /system status" in output


def test_contact_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/contact add",
            "Dinula",
            "Dinu,Din",
            "whatsapp",
            "WhatsApp Web",
            "School friend",
            "/contact list",
            "__CONTACT_SHOW__",
            "/contact find din",
            "__CONTACT_DELETE__",
            "/contact list",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__CONTACT_SHOW__":
            contacts = app._orchestrator.list_contacts()
            return f"/contact show {contacts[0].contact_id}"
        if value == "__CONTACT_DELETE__":
            contacts = app._orchestrator.list_contacts()
            return f"/contact delete {contacts[0].contact_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Contact saved: Dinula" in output
    assert "Contacts:" in output
    assert "Display name: Dinula" in output
    assert "Contact matches for: din" in output
    assert "Contact deleted." in output
    assert "No contacts saved." in output
    assert any(event.event_type == "contact_added" for event in events)
    assert any(event.event_type == "contact_viewed" for event in events)
    assert any(event.event_type == "contact_found" for event in events)
    assert any(event.event_type == "contact_deleted" for event in events)


def test_contact_find_is_case_insensitive_and_unknown_is_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/contact add",
            "Dinula",
            "Dinu,DIN",
            "whatsapp",
            "WhatsApp Web",
            "",
            "/contact find dInU",
            "/contact find unknown",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Contact matches for: dInU" in output
    assert "- Dinula (whatsapp)" in output
    assert "No contacts found for: unknown" in output


def test_contact_add_rejects_secret_like_notes(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/contact add",
            "Dinula",
            "",
            "whatsapp",
            "WhatsApp Web",
            "password is 1234",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Contact notes must not store passwords, secret keys, tokens, or lock codes." in output
    assert app._orchestrator.list_contacts() == ()


def test_browser_planner_uses_known_contact_and_suggests_add_for_unknown(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/contact add",
            "Dinula",
            "Dinu",
            "whatsapp",
            "WhatsApp Web",
            "School friend",
            "/browser plan send screenshot to Dinula",
            "/browser plan message Unknown",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Contact lookup:" in output
    assert "Dinula | preferred channel: whatsapp | hint: WhatsApp Web" in output
    assert "Unknown contact: Unknown. Add it with /contact add." in output


def test_capability_and_eval_include_contact_lookup_summary(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/contact add",
            "Dinula",
            "Dinu",
            "whatsapp",
            "WhatsApp Web",
            "",
            "/capability plan send screenshot to Dinula",
            "/eval prompt send screenshot to Dinula",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager, assistant_identity=_IDENTITY),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "contact_lookup" in output
    assert "/contact find Dinula" in output
    assert "Contact summary: Dinula | preferred channel: whatsapp | hint: WhatsApp Web" in output


def test_behavior_router_does_not_route_unsafe_request(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["open Chrome", "/history", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    turns = memory_manager.get_turns_by_session("session-1")
    assert exit_code == 0
    assert provider.calls == 0
    assert "OS actions are disabled in this build" in output
    assert len(turns) == 1


def test_router_explain_unknown_and_no_shell_generation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/router explain run powershell rm -rf /", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Route type: conversation" in output
    assert "Command:" not in output


def test_recovery_explains_app_unavailable(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open browser", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )
    app._is_preview_available = lambda resolved_app: False  # type: ignore[method-assign]

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Application is allowlisted but not available on this system." in output
    assert "I understood this as" in output
    assert "Likely reason:" in output
    assert any(event.event_type == "recovery_explanation_generated" and event.target == "app_unavailable" for event in events)


def test_recovery_explains_no_pending_preview(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workflow confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "No pending workflow preview. Run /workflow preview <workflow_id> first." in output
    assert "There is no workflow waiting for confirmation." in output
    assert "/workflow preview <workflow_id>" in output
    assert any(event.event_type == "recovery_explanation_generated" and event.target == "no_pending_workflow_preview" for event in events)


def test_recovery_explains_no_current_project(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workspace plan", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "No current project selected." in output
    assert "LEO does not currently know which project to use." in output
    assert "/project set <name> <path>" in output
    assert any(event.event_type == "recovery_explanation_generated" and event.target == "no_current_project" for event in events)


def test_recovery_explains_unknown_workflow_id(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workflow show missing", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "Workflow not found." in output
    assert "That ID does not match a saved item." in output
    assert "/workflow list" in output
    assert any(event.event_type == "recovery_explanation_generated" and event.target == "unknown_id" for event in events)


def test_recovery_explains_empty_response(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    class _NoResultOrchestrator(Orchestrator):
        def receive_event(self, event) -> None:
            _ = event

    inputs = iter(["hello there", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=_NoResultOrchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "LEO could not complete that request." in output
    assert "I could not map that request to a local capability or provider response." in output
    assert "/check all" in output
    assert "/suggest" in output
    assert any(event.event_type == "recovery_explanation_generated" and event.target == "empty_response" for event in events)


def test_recover_command_is_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/recover No current project selected.", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert "LEO does not currently know which project to use." in output
    assert "/project set <name> <path>" in output
    assert any(event.event_type == "recovery_explanation_generated" and event.target == "no_current_project" for event in events)


def test_memory_commands_are_not_persisted_and_invalid_memory_command_returns_help(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/memory nope", "/memory stats", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="hello",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Unknown memory command. Try: /memory stats, /memory sessions, /memory clear-session" in output
    assert before == after


def test_task_add_does_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/task add study physics at 7", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    tasks = memory_manager.list_local_tasks(limit=20)
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Task added: 1. study physics at 7" in output
    assert len(tasks) == 1
    assert tasks[0].text == "study physics at 7"
    assert before == after


def test_task_list_shows_tasks_and_invalid_limit_falls_back(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/task list 50", "/task list nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    for index in range(25):
        memory_manager.add_local_task(f"task {index}", session_id=f"session-{index}")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    sections = output.split("Tasks:")
    assert exit_code == 0
    assert provider.calls == 0
    assert "1. [open] task 24" in output
    assert "25. [open] task 0" in sections[1]
    assert "task 24" in sections[2]
    assert "task 4" not in sections[2]


def test_task_done_number_uuid_and_invalid(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    first = memory_manager.add_local_task("study physics", session_id="session-1")
    second = memory_manager.add_local_task("revise chemistry", session_id="session-1")
    inputs = iter(["/task done 1", f"/task done {first.id}", "/task done missing", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    tasks = memory_manager.list_local_tasks(limit=20)
    assert exit_code == 0
    assert provider.calls == 0
    assert "Task completed: revise chemistry" in output
    assert "Task completed: study physics" in output
    assert "Task not found." in output
    assert tasks[0].status == "done"
    assert tasks[1].status == "done"
    assert memory_manager.complete_local_task(second.id, visible_limit=20) is None


def test_note_add_and_list_do_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    for index in range(25):
        memory_manager.add_note(f"note {index}", session_id=f"session-{index}")
    inputs = iter(["/note add Remember LM Studio model config", "/note list 50", "/note list nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    notes = memory_manager.list_notes(limit=20)
    sections = output.split("Notes:")
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Note added: Remember LM Studio model config" in output
    assert "1. Remember LM Studio model config" in output
    assert "26. note 0" in sections[1]
    assert "note 24" in sections[2]
    assert "note 4" not in sections[2]
    assert notes[0].text == "Remember LM Studio model config"
    assert before == after


def test_invalid_task_and_note_commands_return_help(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/task nope", "/note nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Unknown task command. Try: /task add <text>, /task list, or /task done <task_id_or_number>" in output
    assert "Unknown note command. Try: /note add <text> or /note list" in output


def test_brief_does_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/brief", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    memory_manager.add_note("Remember LM Studio model config", session_id="session-1")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="explain RAM simply",
            assistant_response="RAM stores active data.",
            source="interface.cli",
            success=True,
        )
    )
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Daily brief:" in output
    assert "1. study physics at 7" in output
    assert "1. Remember LM Studio model config" in output
    assert "Suggested focus:" in output
    assert "study physics at 7" in output
    assert before == after


def test_brief_handles_no_data(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/brief", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "No open tasks." in output
    assert "No recent notes." in output
    assert "No recent conversation context." in output
    assert "Create one clear task." in output
    assert "Add one task with /task add <your task>" in output


def test_tasks_commands_do_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks analyze", "/tasks suggest", "/tasks cleanup-preview", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    memory_manager.add_local_task("study", session_id="session-1")
    before_turns = len(memory_manager.get_recent_turns())
    before_tasks = len(memory_manager.list_local_tasks(limit=50))
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    after_turns = len(memory_manager.get_recent_turns())
    after_tasks = len(memory_manager.list_local_tasks(limit=50))
    assert exit_code == 0
    assert provider.calls == 0
    assert "Task analysis:" in output
    assert "Suggested next task:" in output
    assert "Cleanup preview:" in output
    assert before_turns == after_turns
    assert before_tasks == after_tasks


def test_tasks_analyze_reports_duplicates_vague_and_time_related(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks analyze", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    memory_manager.add_local_task("study", session_id="session-1")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Duplicate tasks:" in output
    assert "study physics at 7" in output
    assert "Vague tasks:" in output
    assert "1. study" in output
    assert "Time-related tasks:" in output


def test_tasks_suggest_prefers_time_related_specific_task(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks suggest", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study", session_id="session-1")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Suggested next task:" in output
    assert "study physics at 7" in output
    assert "It has a time reference and is specific." in output


def test_tasks_cleanup_preview_no_duplicates(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks cleanup-preview", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "No duplicate tasks found." in output


def test_tasks_cleanup_preview_stores_pending_proposal_without_deleting(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks cleanup-preview", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    first = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    second = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    tasks = memory_manager.list_local_tasks(limit=20)
    assert exit_code == 0
    assert "Keep:" in output
    assert "Remove:" in output
    assert len(tasks) == 2
    assert app._pending_task_cleanup is not None
    assert app._pending_task_cleanup.keep_task_ids == (first.id,)
    assert app._pending_task_cleanup.remove_task_ids == (second.id,)


def test_tasks_cleanup_confirm_without_preview_refuses(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks cleanup-confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "No pending cleanup. Run /tasks cleanup-preview first." in output


def test_tasks_cleanup_confirm_deletes_only_previewed_ids_and_clears_state(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks cleanup-preview", "/tasks cleanup-confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    oldest = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    duplicate = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    other = memory_manager.add_local_task("revise chemistry", session_id="session-1")
    before_turns = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    tasks = memory_manager.list_local_tasks(limit=20)
    task_ids = {task.id for task in tasks}
    after_turns = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Removed 1 duplicate task." in output
    assert oldest.id in task_ids
    assert other.id in task_ids
    assert duplicate.id not in task_ids
    assert app._pending_task_cleanup is None
    assert before_turns == after_turns


def test_tasks_cleanup_confirm_skips_missing_tasks_safely(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks cleanup-preview", "/tasks cleanup-confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    duplicate = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    original_confirm = app._confirm_task_cleanup

    def _wrapped_confirm() -> str:
        if app._pending_task_cleanup is not None:
            memory_manager.delete_local_tasks_by_ids([duplicate.id])
        return original_confirm()

    app._confirm_task_cleanup = _wrapped_confirm  # type: ignore[method-assign]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Removed 0 duplicate tasks. 1 task could not be removed." in output


def test_task_add_and_done_invalidate_pending_cleanup(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/tasks cleanup-preview",
            "/task add new task",
            "/tasks cleanup-confirm",
            "/tasks cleanup-preview",
            "/task done 1",
            "/tasks cleanup-confirm",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert output.count("No pending cleanup. Run /tasks cleanup-preview first.") == 2


def test_tasks_cleanup_preview_no_duplicates_creates_no_pending_cleanup(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks cleanup-preview", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics at 7", session_id="session-1")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    _ = capsys.readouterr().out
    assert exit_code == 0
    assert app._pending_task_cleanup is None


def test_tasks_cleanup_preview_does_not_include_completed_tasks(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/tasks cleanup-preview", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    open_task = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    duplicate = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    done_task = memory_manager.add_local_task("study physics at 7", session_id="session-1")
    memory_manager.complete_local_task(done_task.id, visible_limit=20)
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )

    exit_code = app.run()

    _ = capsys.readouterr().out
    assert exit_code == 0
    assert app._pending_task_cleanup is not None
    assert app._pending_task_cleanup.keep_task_ids == (open_task.id,)
    assert app._pending_task_cleanup.remove_task_ids == (duplicate.id,)


def test_system_commands_do_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/system status", "/system resources", "/system processes", "/system context", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeInspector:
        def get_status(self):
            from perception.system_monitor.system_inspector import SystemStatus

            return SystemStatus(os="Windows 11", cpu_percent=23.0, memory_percent=45.0, uptime=8040.0)

        def get_resources(self):
            from perception.system_monitor.system_inspector import SystemResources

            return SystemResources(
                cpu_percent=23.0,
                cpu_count=8,
                memory_total=16 * 1024**3,
                memory_used=7 * 1024**3,
                memory_percent=45.0,
                disk_total=512 * 1024**3,
                disk_used=120 * 1024**3,
                disk_percent=23.0,
            )

        def get_processes(self, limit: int = 10):
            from perception.system_monitor.system_inspector import ProcessInfo

            _ = limit
            return [
                ProcessInfo(pid=1, name="chrome.exe", cpu_percent=12.0, memory_percent=8.0),
                ProcessInfo(pid=2, name="python.exe", cpu_percent=5.0, memory_percent=3.0),
            ]

        def get_context(self, limit: int = 5):
            from perception.system_monitor.system_inspector import SystemContext

            _ = limit
            return SystemContext(
                active_processes=["chrome.exe", "code.exe", "python.exe"],
                top_cpu_process="chrome.exe",
                top_memory_process="chrome.exe",
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )
    app._system_inspector = _FakeInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "System status:" in output
    assert "System resources:" in output
    assert "Top processes:" in output
    assert "System context:" in output
    assert before == after


def test_system_processes_invalid_limit_falls_back(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/system processes nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeInspector:
        def get_processes(self, limit: int = 10):
            from perception.system_monitor.system_inspector import ProcessInfo

            assert limit == 10
            return [ProcessInfo(pid=1, name="chrome.exe", cpu_percent=12.0, memory_percent=8.0)]

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )
    app._system_inspector = _FakeInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "chrome.exe" in output


def test_cli_handles_system_inspector_failure(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/system status", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _BrokenInspector:
        def get_status(self):
            raise RuntimeError("broken")

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )
    app._system_inspector = _BrokenInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "System information is unavailable right now." in output


def test_plan_does_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/plan my laptop is slow", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeInspector:
        def get_status(self):
            from perception.system_monitor.system_inspector import SystemStatus

            return SystemStatus(os="Windows 11", cpu_percent=82.0, memory_percent=78.0, uptime=3600.0)

        def get_resources(self):
            from perception.system_monitor.system_inspector import SystemResources

            return SystemResources(
                cpu_percent=82.0,
                cpu_count=8,
                memory_total=16 * 1024**3,
                memory_used=12 * 1024**3,
                memory_percent=78.0,
                disk_total=512 * 1024**3,
                disk_used=120 * 1024**3,
                disk_percent=23.0,
            )

        def get_processes(self, limit: int = 10):
            from perception.system_monitor.system_inspector import ProcessInfo

            _ = limit
            return [ProcessInfo(pid=1, name="chrome.exe", cpu_percent=12.0, memory_percent=8.0)]

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )
    app._system_inspector = _FakeInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Action plan:" in output
    assert "CPU usage: 82%" in output
    assert "Memory usage: 78%" in output
    assert "Top process: chrome.exe" in output
    assert "Execution:" in output
    assert "Disabled in this build." in output
    assert before == after


def test_plan_unknown_request_is_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/plan help with something", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeInspector:
        def get_status(self):
            from perception.system_monitor.system_inspector import SystemStatus

            return SystemStatus(os="Windows 11", cpu_percent=20.0, memory_percent=30.0, uptime=3600.0)

        def get_resources(self):
            from perception.system_monitor.system_inspector import SystemResources

            return SystemResources(
                cpu_percent=20.0,
                cpu_count=8,
                memory_total=16 * 1024**3,
                memory_used=5 * 1024**3,
                memory_percent=30.0,
                disk_total=512 * 1024**3,
                disk_used=120 * 1024**3,
                disk_percent=23.0,
            )

        def get_processes(self, limit: int = 10):
            _ = limit
            return []

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )
    app._system_inspector = _FakeInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Clarify the exact outcome you want." in output
    assert "Disabled in this build." in output


def test_plan_invalid_input_and_inspector_failure(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/plan", "/plan my laptop is slow", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _BrokenInspector:
        def get_status(self):
            raise RuntimeError("broken")

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager),
        session_id="session-1",
    )
    app._system_inspector = _BrokenInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Usage: /plan <request>" in output
    assert "System data unavailable" in output
    assert "Disabled in this build." in output


def test_open_creates_proposal_but_does_not_execute(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open chrome", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = app_name
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            return ResolvedApp(name="chrome", command="chrome", platform="windows")

    class _FakeLauncher:
        def __init__(self) -> None:
            self.calls = 0

        def open_app(self, resolved_app):
            _ = resolved_app
            self.calls += 1
            raise AssertionError("should not execute during preview")

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]
    app._application_launcher = _FakeLauncher()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Execution preview:" in output
    assert "Requires confirmation: yes" in output
    assert app._pending_execution_proposal is not None
    assert before == after


def test_confirm_executes_pending_proposal_and_clears(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open chrome", "/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            if app_name == "chrome":
                return ResolvedApp(name="chrome", command="chrome", platform="windows")
            return None

    class _FakeLauncher:
        def __init__(self) -> None:
            self.calls = 0

        def open_app(self, resolved_app):
            from execution.core.execution_result import ExecutionResult

            self.calls += 1
            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=True,
                execution_time_ms=1,
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    launcher = _FakeLauncher()
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]
    app._application_launcher = launcher  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert launcher.calls == 1
    assert "Opened application: chrome" in output
    assert app._pending_execution_proposal is None
    assert before == after


def test_confirm_without_proposal_refuses(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "No pending execution. Run /open <app_name> first." in output


def test_cancel_clears_pending_proposal(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open chrome", "/cancel", "/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = app_name
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            return ResolvedApp(name="chrome", command="chrome", platform="windows")

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Pending execution cancelled." in output
    assert "No pending execution. Run /open <app_name> first." in output
    assert app._pending_execution_proposal is None


def test_open_unsupported_and_unsafe_inputs_are_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open unknown", "/open chrome.exe --incognito", "/open chrome & del *", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _EmptyAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = app_name
            _ = platform_name
            return None

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _EmptyAllowlist()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Unsupported or unavailable application." in output
    assert output.count("Unsupported or unsafe application name.") == 2


def test_failed_confirm_clears_proposal(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open chrome", "/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            if app_name == "chrome":
                return ResolvedApp(name="chrome", command="chrome", platform="windows")
            return None

    class _FailingLauncher:
        def open_app(self, resolved_app):
            from execution.core.execution_result import ExecutionResult

            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=False,
                execution_time_ms=1,
                error="Application is not installed or not available: chrome",
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]
    app._application_launcher = _FailingLauncher()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Application is not installed or not available: chrome" in output
    assert app._pending_execution_proposal is None


def test_open_records_proposal_created_audit_event(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open notepad", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            if app_name == "notepad":
                return ResolvedApp(name="notepad", command="notepad", platform="windows")
            return None

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Execution preview:" in output
    assert [event.event_type for event in events] == ["proposal_created"]
    assert events[0].target == "notepad"


def test_cancel_records_proposal_cancelled_audit_event(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open notepad", "/cancel", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            if app_name == "notepad":
                return ResolvedApp(name="notepad", command="notepad", platform="windows")
            return None

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Pending execution cancelled." in output
    assert [event.event_type for event in events] == ["proposal_cancelled", "proposal_created"]


def test_confirm_records_confirm_and_success_audit_events(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open chrome", "/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            if app_name == "chrome":
                return ResolvedApp(name="chrome", command="chrome", platform="windows")
            return None

    class _FakeLauncher:
        def open_app(self, resolved_app):
            from execution.core.execution_result import ExecutionResult

            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=True,
                execution_time_ms=1,
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]
    app._application_launcher = _FakeLauncher()  # type: ignore[assignment]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Opened application: chrome" in output
    assert [event.event_type for event in events] == ["execution_succeeded", "confirm_requested", "proposal_created"]


def test_confirm_records_execution_failed_audit_event(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open chrome", "/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            if app_name == "chrome":
                return ResolvedApp(name="chrome", command="chrome", platform="windows")
            return None

    class _FailingLauncher:
        def open_app(self, resolved_app):
            from execution.core.execution_result import ExecutionResult

            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=False,
                execution_time_ms=1,
                error="Application is not installed or not available: chrome",
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]
    app._application_launcher = _FailingLauncher()  # type: ignore[assignment]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Application is not installed or not available: chrome" in output
    assert [event.event_type for event in events] == ["execution_failed", "confirm_requested", "proposal_created"]


def test_confirm_without_proposal_records_audit_event(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "No pending execution. Run /open <app_name> first." in output
    assert [event.event_type for event in events] == ["confirm_without_proposal"]


def test_execution_audit_write_failure_does_not_block_open_or_confirm(monkeypatch, capsys, caplog, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open chrome", "/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeAllowlist:
        def resolve(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety.app_allowlist import ResolvedApp

            if app_name == "chrome":
                return ResolvedApp(name="chrome", command="chrome", platform="windows")
            return None

    class _FakeLauncher:
        def open_app(self, resolved_app):
            from execution.core.execution_result import ExecutionResult

            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=True,
                execution_time_ms=1,
            )

    class _FailingAuditRepository:
        def record_event(self, event) -> None:
            _ = event
            raise RuntimeError("audit write failed")

        def get_recent_events(self, limit: int = 20):
            _ = limit
            return ()

        def get_events_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            _ = limit
            return ()

        def get_last_event(self):
            return None

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(
        bus,
        sqlite_path=sandbox_tmp_path / "leo.sqlite3",
        execution_audit_repository=_FailingAuditRepository(),
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _FakeAllowlist()  # type: ignore[assignment]
    app._application_launcher = _FakeLauncher()  # type: ignore[assignment]

    caplog.set_level(logging.WARNING)
    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Execution preview:" in output
    assert "Opened application: chrome" in output
    assert "Failed to persist execution audit event" in caplog.text


def test_execution_history_commands_do_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/execution history", "/execution history all", "/execution last", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    memory_manager.record_execution_audit_event(
        ExecutionAuditEvent.create(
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
    )
    memory_manager.record_execution_audit_event(
        ExecutionAuditEvent.create(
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
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Execution history:" in output
    assert "proposal_created" in output
    assert "execution_succeeded" in output
    assert "Latest execution event:" in output
    assert before == after


def test_execution_history_current_session_only_and_all_sessions(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/execution history", "/execution history all", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.record_execution_audit_event(
        ExecutionAuditEvent.create(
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
    )
    memory_manager.record_execution_audit_event(
        ExecutionAuditEvent.create(
            session_id="other-session",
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
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    parts = output.split("Execution history:")
    assert exit_code == 0
    assert "notepad" in parts[1]
    assert "chrome" not in parts[1]
    assert "chrome" in parts[2]


def test_open_aliases_resolve_to_canonical_apps(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open browser", "/open editor", "/open notes", "/open google chrome", "/open vs code", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _AliasAllowlist:
        def resolve_match(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            from execution.safety import AppResolution, ResolvedApp

            normalized = " ".join(app_name.strip().lower().split())
            mapping = {
                "browser": ResolvedApp(name="chrome", command="chrome", platform="windows"),
                "editor": ResolvedApp(name="vscode", command="code", platform="windows"),
                "notes": ResolvedApp(name="notepad", command="notepad", platform="windows"),
                "google chrome": ResolvedApp(name="chrome", command="chrome", platform="windows"),
                "vs code": ResolvedApp(name="vscode", command="code", platform="windows"),
            }
            return AppResolution(resolved_app=mapping.get(normalized), matched_input=normalized)

        def resolve(self, app_name: str, platform_name: str | None = None):
            return self.resolve_match(app_name, platform_name).resolved_app

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _AliasAllowlist()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Target: browser" in output
    assert "Resolved app: chrome" in output
    assert "Target: editor" in output
    assert "Resolved app: vscode" in output
    assert "Target: notes" in output
    assert "Resolved app: notepad" in output
    assert "Target: google chrome" in output
    assert "Target: vs code" in output
    assert before == after


def test_open_alias_matching_is_exact_after_normalization(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open   GOOGLE   CHROME   ", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Target: google chrome" in output
    assert "Resolved app: chrome" in output


def test_open_ambiguous_alias_and_unavailable_app_are_handled_safely(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open browser", "/open editor", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: None)

    class _ResolutionAllowlist:
        def __init__(self) -> None:
            self.calls = 0

        def resolve_match(self, app_name: str, platform_name: str | None = None):
            _ = platform_name
            self.calls += 1
            from execution.safety import AppResolution, ResolvedApp

            normalized = " ".join(app_name.strip().lower().split())
            if normalized == "browser":
                return AppResolution(resolved_app=None, matched_input=normalized, ambiguous=True)
            if normalized == "editor":
                return AppResolution(
                    resolved_app=ResolvedApp(name="vscode", command="code", platform="windows"),
                    matched_input=normalized,
                )
            return AppResolution(resolved_app=None, matched_input=normalized)

        def resolve(self, app_name: str, platform_name: str | None = None):
            return self.resolve_match(app_name, platform_name).resolved_app

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._app_allowlist = _ResolutionAllowlist()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Ambiguous application alias. Use a more specific app name." in output
    assert "Application is allowlisted but not available on this system." in output


def test_windows_builtins_preview_even_when_which_misses(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open notes", "/open calculator", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: None)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Target: notes" in output
    assert "Resolved app: notepad" in output
    assert "Target: calculator" in output
    assert app._pending_execution_proposal is not None


def test_confirm_uses_canonical_app_and_audit_target(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/open browser", "/confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("interface.cli.cli_app.shutil.which", lambda command: command)

    class _FakeLauncher:
        def __init__(self) -> None:
            self.calls = 0
            self.last_name = None
            self.last_command = None

        def open_app(self, resolved_app):
            from execution.core.execution_result import ExecutionResult

            self.calls += 1
            self.last_name = resolved_app.name
            self.last_command = resolved_app.command
            return ExecutionResult.create(
                action_id=f"application.launch.{resolved_app.name}",
                success=True,
                execution_time_ms=1,
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    launcher = _FakeLauncher()
    app._application_launcher = launcher  # type: ignore[assignment]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert launcher.calls == 1
    assert launcher.last_name == "chrome"
    assert launcher.last_command == "chrome"
    assert "Opened application: chrome" in output
    assert events[0].event_type == "execution_succeeded"
    assert events[0].target == "chrome"
    assert events[1].event_type == "confirm_requested"
    assert events[2].event_type == "proposal_created"
    assert events[2].target == "chrome"


def test_files_commands_do_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files list downloads", "/files inspect downloads", "/files recent", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeFileInspector:
        def list_items(self, location_key: str, limit: int = 20):
            from perception.files.file_inspector import FileItem

            assert location_key == "downloads"
            assert limit == 20
            return [FileItem(name="report.pdf", kind="file", size_bytes=2400, modified_at="2026-05-04")]

        def inspect(self, location_key: str):
            from perception.files.file_inspector import FileInspection, FileItem

            assert location_key == "downloads"
            return FileInspection(
                location="downloads",
                visible_items=2,
                folder_count=1,
                file_count=1,
                direct_file_size_bytes=2400,
                top_extensions=[(".pdf", 1)],
                newest_items=[FileItem(name="report.pdf", kind="file", size_bytes=2400, modified_at="2026-05-04")],
                largest_files=[FileItem(name="report.pdf", kind="file", size_bytes=2400, modified_at="2026-05-04")],
            )

        def recent_files(self, limit: int = 20):
            from perception.files.file_inspector import FileItem

            assert limit == 20
            return [FileItem(name="report.pdf", kind="file", size_bytes=2400, modified_at="2026-05-04")]

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._file_inspector = _FakeFileInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Files in downloads:" in output
    assert "Inspection for downloads:" in output
    assert "Recent files:" in output
    assert before == after


def test_files_unsupported_and_unsafe_locations_are_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(
        [
            "/files list archives",
            "/files list ../downloads",
            "/files list C:\\Users",
            "/files list https://example.com",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert output.count("Unsupported location. Try: downloads, desktop, documents, pictures, music, videos, or project.") == 4


def test_files_list_limit_and_invalid_limit_fallback(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files list downloads 50", "/files recent nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeFileInspector:
        def list_items(self, location_key: str, limit: int = 20):
            from perception.files.file_inspector import FileItem

            assert location_key == "downloads"
            assert limit == 50
            return [FileItem(name="report.pdf", kind="file", size_bytes=2400, modified_at="2026-05-04")]

        def inspect(self, location_key: str):
            raise AssertionError("should not be called")

        def recent_files(self, limit: int = 20):
            from perception.files.file_inspector import FileItem

            assert limit == 20
            return [FileItem(name="recent.pdf", kind="file", size_bytes=100, modified_at="2026-05-04")]

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._file_inspector = _FakeFileInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "report.pdf" in output
    assert "recent.pdf" in output


def test_files_commands_handle_missing_permission_and_os_errors(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files list downloads", "/files inspect downloads", "/files recent", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _BrokenFileInspector:
        def __init__(self) -> None:
            self.calls = 0

        def list_items(self, location_key: str, limit: int = 20):
            _ = location_key
            _ = limit
            raise FileNotFoundError("missing")

        def inspect(self, location_key: str):
            _ = location_key
            raise PermissionError("denied")

        def recent_files(self, limit: int = 20):
            _ = limit
            raise OSError("broken")

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._file_inspector = _BrokenFileInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Location is unavailable on this system." in output
    assert "File inspection is unavailable for that location." in output
    assert "File inspection failed safely." in output


def test_files_plan_does_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files plan downloads", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakePlanner:
        def plan(self, location_key: str, inspector) -> object:
            _ = inspector
            from intelligence.planning.file_organization_planner import FileOrganizationPlan

            assert location_key == "downloads"
            return FileOrganizationPlan(
                location="downloads",
                observations=["42 visible items found.", "37 files and 5 folders."],
                suggested_groups=["Documents: .pdf, .txt", "Other: remaining files"],
                suggested_steps=["Review the largest files first.", "Group files by type."],
                execution_allowed=False,
                generated_by="local-file-organization-planner",
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._file_organization_planner = _FakePlanner()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "File organization plan for downloads:" in output
    assert "Documents: .pdf, .txt" in output
    assert "Disabled in this build. This is only a plan." in output
    assert before == after


def test_files_plan_unsupported_and_unsafe_locations_are_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files plan archives", "/files plan ../downloads", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert output.count("Unsupported location. Try: downloads, desktop, documents, pictures, music, videos, or project.") == 2


def test_files_plan_handles_empty_folder_and_failure(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files plan downloads", "/files plan desktop", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _SwitchingPlanner:
        def __init__(self) -> None:
            self.calls = 0

        def plan(self, location_key: str, inspector) -> object:
            _ = inspector
            from intelligence.planning.file_organization_planner import FileOrganizationPlan

            self.calls += 1
            if self.calls == 1:
                return FileOrganizationPlan(
                    location=location_key,
                    observations=["No visible files found."],
                    suggested_groups=[],
                    suggested_steps=["Add or inspect another supported location."],
                    execution_allowed=False,
                    generated_by="local-file-organization-planner",
                )
            return FileOrganizationPlan(
                location=location_key,
                observations=["File inspection unavailable."],
                suggested_groups=[],
                suggested_steps=["Check whether the location is available.", "Retry with another supported location."],
                execution_allowed=False,
                generated_by="local-file-organization-planner",
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._file_organization_planner = _SwitchingPlanner()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "No visible files found." in output
    assert "Add or inspect another supported location." in output
    assert "File inspection unavailable." in output


def test_files_preview_organize_does_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview organize downloads", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakePreviewer:
        def preview_organize(self, location_key: str, inspector) -> object:
            _ = inspector
            from execution.safety.file_operation_preview import FileMovePreview, FileOperationPreview

            assert location_key == "downloads"
            return FileOperationPreview(
                location="downloads",
                folders_to_create=["Documents", "Images"],
                files_to_move=[
                    FileMovePreview("report.pdf", "Documents", "report.pdf", "matched .pdf"),
                    FileMovePreview("image.png", "Images", "image.png", "matched .png"),
                ],
                ignored=["existing folders are not moved", "hidden/system items are skipped"],
                execution_allowed=False,
                generated_by="local-file-operation-previewer",
            )

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._file_operation_previewer = _FakePreviewer()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "File operation preview for downloads:" in output
    assert "Documents" in output
    assert "report.pdf -> Documents/report.pdf" in output
    assert "Run /files confirm to execute or /files cancel to cancel." in output
    assert "No filesystem changes were made." in output
    assert before == after


def test_files_preview_organize_unsupported_and_unsafe_locations_are_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview organize archives", "/files preview organize ../downloads", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert output.count("Unsupported location. Try: downloads, desktop, documents, pictures, music, videos, or project.") == 2


def test_files_preview_invalid_forms_return_help(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview", "/files preview delete downloads", "/files preview organize", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    expected = "Unknown files command. Try: /files list, /files inspect, /files recent, /files plan, or /files preview organize <location>"
    assert exit_code == 0
    assert output.count(expected) == 3


def test_files_preview_creates_pending_proposal_without_mutation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview organize downloads", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    source = root / "report.pdf"
    source.write_text("hello", encoding="utf-8")
    app._file_location_resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert app._pending_file_operation is not None
    assert source.exists()
    assert "Run /files confirm to execute or /files cancel to cancel." in output
    assert events[0].event_type == "file_operation_proposal_created"


def test_files_confirm_without_preview_refuses(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "No pending file operation. Run /files preview organize <location> first." in output


def test_files_cancel_clears_pending_proposal_and_audits(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview organize downloads", "/files cancel", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    (root / "report.pdf").write_text("hello", encoding="utf-8")
    app._file_location_resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Pending file operation cancelled." in output
    assert app._pending_file_operation is None
    assert [event.event_type for event in events][:2] == ["file_operation_cancelled", "file_operation_proposal_created"]


def test_files_confirm_executes_previewed_moves_only_and_clears(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview organize downloads", "/files confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    source = root / "report.pdf"
    source.write_text("hello", encoding="utf-8")
    app._file_location_resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert not source.exists()
    assert (root / "Documents" / "report.pdf").exists()
    assert app._pending_file_operation is None
    assert "File operation result:" in output
    assert "Created folders: 1" in output
    assert "Moved files: 1" in output
    assert [event.event_type for event in events][:3] == [
        "file_operation_succeeded",
        "file_operation_confirm_requested",
        "file_operation_proposal_created",
    ]
    assert before == after


def test_files_confirm_skips_overwrite_and_missing_source(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview organize downloads", "/files confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    source = root / "report.pdf"
    source.write_text("hello", encoding="utf-8")
    documents = root / "Documents"
    documents.mkdir()
    (documents / "report.pdf").write_text("existing", encoding="utf-8")
    app._file_location_resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]

    exit_code = app.run()

    events = memory_manager.get_execution_audit_events_by_session("session-1")
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "target already exists" in output
    assert events[0].event_type == "file_operation_failed"
    assert source.exists()


def test_files_confirm_uses_stored_paths_and_audit_failure_does_not_block(monkeypatch, capsys, caplog, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/files preview organize downloads", "/files confirm", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FailingAuditRepository:
        def record_event(self, event) -> None:
            _ = event
            raise RuntimeError("audit write failed")

        def get_recent_events(self, limit: int = 20):
            _ = limit
            return ()

        def get_events_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            _ = limit
            return ()

        def get_last_event(self):
            return None

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(
        bus,
        sqlite_path=sandbox_tmp_path / "leo.sqlite3",
        execution_audit_repository=_FailingAuditRepository(),
    )
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    root = sandbox_tmp_path / "Downloads"
    root.mkdir()
    source = root / "report.pdf"
    source.write_text("hello", encoding="utf-8")
    app._file_location_resolver._SUPPORTED_LOCATIONS = {"downloads": root}  # type: ignore[attr-defined]

    caplog.set_level(logging.WARNING)
    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert (root / "Documents" / "report.pdf").exists()
    assert "Moved files: 1" in output
    assert "Failed to persist execution audit event" in caplog.text


def test_project_commands_do_not_call_provider_or_persist_conversation(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "pyproject.toml").write_text("[project]\nname='leo'\n", encoding="utf-8")
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (project_root / "tests").mkdir()

    inputs = iter(
        [
            f"/project set leo {project_root}",
            "/project current",
            "/project list",
            "/project brief",
            "/project files",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._project_inspector = ProjectInspector(project_root=sandbox_tmp_path)

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    assert exit_code == 0
    assert provider.calls == 0
    assert "Project saved:" in output
    assert "Current project:" in output
    assert "Projects:" in output
    assert "Project brief:" in output
    assert "Project files:" in output
    assert before == after


def test_project_select_changes_current(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    first = sandbox_tmp_path / "leo"
    second = sandbox_tmp_path / "sentra"
    first.mkdir()
    second.mkdir()
    inputs = iter(
        [
            f"/project set leo {first}",
            f"/project set sentra {second}",
            "/project select leo",
            "/project current",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._project_inspector = ProjectInspector(project_root=sandbox_tmp_path)

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Current project set to: leo" in output
    assert "Name: leo" in output


def test_project_invalid_name_and_unsafe_paths_are_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    file_path = sandbox_tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    inputs = iter(
        [
            f"/project set ../bad {project_root}",
            "/project set leo https://example.com",
            f"/project set leo {sandbox_tmp_path / 'missing'}",
            f"/project set leo {file_path}",
            "/project select missing",
            "/project current",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._project_inspector = ProjectInspector(project_root=sandbox_tmp_path)

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Invalid project name." in output
    assert output.count("Unsafe or unsupported project path.") == 3
    assert "Project not found." in output
    assert "No current project selected." in output


def test_project_files_limit_falls_back_to_30(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter([f"/project set leo {project_root}", "/project files nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    class _FakeProjectInspector(ProjectInspector):
        def __init__(self) -> None:
            super().__init__(project_root=sandbox_tmp_path)

        def list_files(self, project: ProjectWorkspace, limit: int = 30):
            from perception.files.file_inspector import FileItem

            _ = project
            assert limit == 30
            return [FileItem(name="main.py", kind="file", size_bytes=10, modified_at="2026-05-04")]

        def validate_project_path(self, path_text: str):
            return Path(path_text).resolve()

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._project_inspector = _FakeProjectInspector()  # type: ignore[assignment]

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "main.py" in output


def test_workflow_create_list_show_delete_and_audit(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "/workflow create",
            "status check",
            "Inspect runtime state",
            '[{"type":"inspect_project","parameters":{"scope":"current"},"description":"Inspect current project"}]',
            "system,project",
            "/workflow list",
            "__SHOW__",
            "__DELETE__",
            "/workflow list",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__SHOW__":
            workflows = app._orchestrator.list_workflows()
            return f"/workflow show {workflows[0].workflow_id}"
        if value == "__DELETE__":
            workflows = app._orchestrator.list_workflows()
            return f"/workflow delete {workflows[0].workflow_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    before = len(memory_manager.get_recent_turns())
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")
    app._project_inspector = ProjectInspector(project_root=sandbox_tmp_path)

    exit_code = app.run()

    output = capsys.readouterr().out
    after = len(memory_manager.get_recent_turns())
    events = memory_manager.get_execution_audit_events_by_session("session-1")
    assert exit_code == 0
    assert provider.calls == 0
    assert "Workflow saved:" in output
    assert "Workflows:" in output
    assert "Workflow:" in output
    assert "Workflow deleted." in output
    assert "No workflows saved." in output
    assert any(event.event_type == "workflow_created" for event in events)
    assert any(event.event_type == "workflow_viewed" for event in events)
    assert any(event.event_type == "workflow_deleted" for event in events)
    assert before == after


def test_workflow_invalid_structure_is_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workflow create", "bad", "desc", '{"type":"broken"}', "", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Invalid workflow structure." in output


def test_workflow_show_and_delete_missing(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workflow show missing", "/workflow delete missing", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(orchestrator=Orchestrator(event_bus=bus, execution_manager=manager, memory_manager=memory_manager), session_id="session-1")

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert output.count("Workflow not found.") == 2


def test_workflow_template_commands_create_and_audit(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "/workflow templates",
            "/workflow show-template coding-session-preparation",
            "/workflow create-from-template coding-session-preparation Focus Prep",
            "exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")
    workflows = memory_manager.list_workflows()

    assert exit_code == 0
    assert provider.calls == 0
    assert "Workflow templates:" in output
    assert "Workflow template:" in output
    assert "Workflow saved:" in output
    assert len(workflows) == 1
    assert workflows[0].name == "Focus Prep"
    assert workflows[0].associated_project_id is not None
    assert any(event.event_type == "workflow_created_from_template" for event in events)
    assert before == after


def test_workflow_template_unknown_is_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workflow show-template missing-template", "/workflow create-from-template missing-template", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert output.count("Workflow template not found.") == 2


def test_workspace_plan_for_current_project_is_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "pyproject.toml").write_text("[project]\nname='leo'\n", encoding="utf-8")
    (project_root / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (project_root / "tests").mkdir()
    inputs = iter([f"/project set leo {project_root}", "/workspace plan", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "Workspace preparation plan:" in output
    assert "Detected project type: Python project" in output
    assert "python -m pytest" in output
    assert any(event.event_type == "workspace_plan_created" and event.success is True for event in events)
    assert before == after


def test_workspace_plan_without_current_project_is_handled_safely(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workspace plan", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "No current project selected." in output
    assert any(
        event.event_type == "workspace_plan_created"
        and event.success is False
        and event.error == "No current project selected."
        for event in events
    )
    assert before == after


def test_project_recent_activity_is_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "older.py").write_text("a", encoding="utf-8")
    (project_root / "newer.txt").write_text("b", encoding="utf-8")
    inputs = iter([f"/project set leo {project_root}", "/project recent nope", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "Recent project activity:" in output
    assert "Project: leo" in output
    assert "newer.txt" in output
    assert any(
        event.event_type == "project_recent_activity_viewed"
        and event.success is True
        for event in events
    )
    assert before == after


def test_project_recent_activity_without_current_project_is_handled_safely(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/project recent", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "No current project selected." in output
    assert any(
        event.event_type == "project_recent_activity_viewed"
        and event.success is False
        and event.error == "No current project selected."
        for event in events
    )
    assert before == after


def test_project_memory_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "/project memory add goal release_goal Ship memory safely",
            "/project memory add issue failing_test Pytest regression noted",
            "/project memory list",
            "/project memory list issue",
            "__PROJECT_MEMORY_SHOW__",
            "__PROJECT_MEMORY_DELETE__",
            "/project memory list goal",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__PROJECT_MEMORY_SHOW__":
            memories = app._orchestrator.list_project_memories(current_project.id)
            return f"/project memory show {memories[0].project_memory_id}"
        if value == "__PROJECT_MEMORY_DELETE__":
            memories = app._orchestrator.list_project_memories(current_project.id, "goal")
            return f"/project memory delete {memories[0].project_memory_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )
    current_project = app._orchestrator.save_project_workspace("leo", str(project_root))

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")
    remaining_memories = app._orchestrator.list_project_memories(current_project.id)

    assert exit_code == 0
    assert provider.calls == 0
    assert before == after
    assert len(app._orchestrator.get_execution_results()) == 0
    assert "Project memory saved:" in output
    assert "Project memories for leo:" in output
    assert "Project memory:" in output
    assert "Project memory deleted." in output
    assert "No project memories saved for type 'goal' in project leo." in output
    assert len(remaining_memories) == 1
    assert remaining_memories[0].project_id == current_project.id
    assert remaining_memories[0].memory_type == "issue"
    assert any(
        event.event_type == "project_memory_added"
        and event.target == current_project.id
        and event.resolved_command == "goal"
        and event.success is True
        for event in events
    )
    assert any(
        event.event_type == "project_memory_viewed"
        and event.target == current_project.id
        and event.resolved_command == "issue"
        and event.success is True
        for event in events
    )
    assert any(
        event.event_type == "project_memory_deleted"
        and event.target == current_project.id
        and event.resolved_command == "goal"
        and event.success is True
        for event in events
    )


def test_project_memory_requires_current_project(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/project memory list", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "No current project selected." in output
    assert before == after
    assert any(
        event.event_type == "project_memory_viewed"
        and event.success is False
        and event.error == "No current project selected."
        for event in events
    )


def test_project_memory_invalid_type_is_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter([f"/project set leo {project_root}", "/project memory add unknown bad_title Content", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    current_project = app._orchestrator.get_current_project_workspace()

    assert exit_code == 0
    assert provider.calls == 0
    assert "Invalid project memory type." in output
    assert before == after
    assert current_project is not None
    assert len(app._orchestrator.list_project_memories(current_project.id)) == 0


def test_session_profile_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "/session suggestions",
            "/session save-suggestion coding-session Focus Mode",
            "/session profiles",
            "__SESSION_SHOW__",
            "__SESSION_DELETE__",
            "/session profiles",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__SESSION_SHOW__":
            profiles = app._orchestrator.list_session_profiles()
            return f"/session show {profiles[0].profile_id}"
        if value == "__SESSION_DELETE__":
            profiles = app._orchestrator.list_session_profiles()
            return f"/session delete {profiles[0].profile_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "Session profile suggestions:" in output
    assert "Session profile saved:" in output
    assert "Session profiles:" in output
    assert "Session profile:" in output
    assert "Session profile deleted." in output
    assert "No session profiles saved." in output
    assert any(event.event_type == "session_profile_created" for event in events)
    assert any(event.event_type == "session_profile_viewed" for event in events)
    assert any(event.event_type == "session_profile_deleted" for event in events)
    assert before == after


def test_session_profile_unknown_suggestion_is_rejected(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/session save-suggestion missing-suggestion", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
    )

    exit_code = app.run()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "Session profile suggestion not found." in output


def test_workflow_preview_confirm_and_cancel_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "__WORKFLOW_PREVIEW__",
            "/workflow confirm",
            "__WORKFLOW_PREVIEW__",
            "/workflow cancel",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__WORKFLOW_PREVIEW__":
            workflows = app._orchestrator.list_workflows()
            return f"/workflow preview {workflows[0].workflow_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    workflow = orchestrator.create_workflow(
        name="coding-session",
        description="Preview and confirm a manual workflow.",
        steps=[
            {"type": "inspect_project", "parameters": {}, "description": "Inspect project"},
            {"type": "open_allowed_app", "parameters": {"app": "notepad"}, "description": "Open notepad"},
            {"type": "summarize_project_state", "parameters": {}, "description": "Unsupported"},
        ],
    )
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    def _fake_open_app(resolved_app):
        _ = resolved_app
        from execution.core.execution_result import ExecutionResult

        return ExecutionResult.create(action_id="workflow.open", success=True, execution_time_ms=1)

    app._application_launcher.open_app = _fake_open_app  # type: ignore[method-assign]

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")
    patterns = memory_manager.list_workflow_patterns()

    assert workflow.workflow_id
    assert exit_code == 0
    assert provider.calls == 0
    assert "Workflow preview:" in output
    assert "Status: executable" in output
    assert "Status: requires_confirmation" in output
    assert "Status: unsupported" in output
    assert "Workflow execution result:" in output
    assert "Pending workflow preview cancelled." in output
    assert any(event.event_type == "workflow_preview_created" for event in events)
    assert any(event.event_type == "workflow_execution_confirmed" for event in events)
    assert any(event.event_type == "workflow_pattern_recorded" for event in events)
    assert any(event.event_type == "workflow_step_executed" for event in events)
    assert any(event.event_type == "workflow_step_skipped" for event in events)
    assert any(event.event_type == "workflow_preview_cancelled" for event in events)
    assert len(patterns) == 1
    assert patterns[0].workflow_id == workflow.workflow_id
    assert patterns[0].usage_count == 1
    assert patterns[0].success_count == 1
    assert patterns[0].failure_count == 0
    assert patterns[0].skipped_step_count == 1
    assert before == after


def test_workflow_confirm_without_preview_and_unknown_preview_are_safe(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workflow confirm", "/workflow preview missing", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())

    output = capsys.readouterr().out
    assert exit_code == 0
    assert provider.calls == 0
    assert "No pending workflow preview. Run /workflow preview <workflow_id> first." in output
    assert "Workflow not found." in output
    assert before == after


def test_workflow_pattern_increments_on_repeated_confirm_and_failure(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "__WORKFLOW_PREVIEW__",
            "/workflow confirm",
            "__WORKFLOW_PREVIEW__",
            "/workflow confirm",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__WORKFLOW_PREVIEW__":
            workflows = app._orchestrator.list_workflows()
            return f"/workflow preview {workflows[0].workflow_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    workflow = orchestrator.create_workflow(
        name="coding-session",
        description="Pattern aggregation coverage.",
        steps=[
            {"type": "open_allowed_app", "parameters": {"app": "notepad"}, "description": "Open notepad"},
        ],
    )
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    call_counter = {"count": 0}

    def _fake_open_app(resolved_app):
        _ = resolved_app
        from execution.core.execution_result import ExecutionResult

        call_counter["count"] += 1
        return ExecutionResult.create(
            action_id="workflow.open",
            success=call_counter["count"] == 1,
            execution_time_ms=1,
            error=None if call_counter["count"] == 1 else "launch failed",
        )

    app._application_launcher.open_app = _fake_open_app  # type: ignore[method-assign]

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    patterns = memory_manager.list_workflow_patterns()

    assert workflow.workflow_id
    assert exit_code == 0
    assert provider.calls == 0
    assert "Workflow execution result:" in output
    assert len(patterns) == 1
    assert patterns[0].workflow_id == workflow.workflow_id
    assert patterns[0].usage_count == 2
    assert patterns[0].success_count == 1
    assert patterns[0].failure_count == 1
    assert patterns[0].skipped_step_count == 0
    assert before == after


def test_workflow_pattern_commands_are_local_and_audited(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    project_root = sandbox_tmp_path / "leo"
    project_root.mkdir()
    (project_root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    inputs = iter(
        [
            f"/project set leo {project_root}",
            "__WORKFLOW_PREVIEW__",
            "/workflow confirm",
            "/workflow patterns",
            "/workflow patterns project",
            "__WORKFLOW_PATTERN_DELETE__",
            "/workflow patterns",
            "exit",
        ]
    )

    def _fake_input(prompt: str = "") -> str:
        value = next(inputs)
        if value == "__WORKFLOW_PREVIEW__":
            workflows = app._orchestrator.list_workflows()
            return f"/workflow preview {workflows[0].workflow_id}"
        if value == "__WORKFLOW_PATTERN_DELETE__":
            patterns = app._orchestrator.list_workflow_patterns()
            return f"/workflow pattern delete {patterns[0].pattern_id}"
        return value

    monkeypatch.setattr("builtins.input", _fake_input)

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    orchestrator = Orchestrator(
        event_bus=bus,
        execution_manager=manager,
        memory_manager=memory_manager,
        assistant_identity=_IDENTITY,
    )
    orchestrator.create_workflow(
        name="coding-session",
        description="Pattern command coverage.",
        steps=[
            {"type": "inspect_project", "parameters": {}, "description": "Inspect project"},
        ],
    )
    app = CLIApp(orchestrator=orchestrator, session_id="session-1")

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "Workflow patterns:" in output
    assert "Project workflow patterns:" in output
    assert "Workflow pattern deleted." in output
    assert "No workflow patterns recorded." in output
    assert any(event.event_type == "workflow_patterns_viewed" and event.success is True for event in events)
    assert any(event.event_type == "workflow_pattern_deleted" and event.success is True for event in events)
    assert before == after


def test_workflow_patterns_project_requires_current_project(monkeypatch, capsys, sandbox_tmp_path: Path) -> None:
    inputs = iter(["/workflow patterns project", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    provider = _FakeProvider()
    bus = EventBus()
    memory_manager = MemoryManager(bus, sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=provider, history_reader=memory_manager))
    app = CLIApp(
        orchestrator=Orchestrator(
            event_bus=bus,
            execution_manager=manager,
            memory_manager=memory_manager,
            assistant_identity=_IDENTITY,
        ),
        session_id="session-1",
    )

    before = len(memory_manager.get_recent_turns())
    exit_code = app.run()
    after = len(memory_manager.get_recent_turns())
    output = capsys.readouterr().out
    events = memory_manager.get_execution_audit_events_by_session("session-1")

    assert exit_code == 0
    assert provider.calls == 0
    assert "No current project selected." in output
    assert before == after
    assert any(
        event.event_type == "workflow_patterns_viewed"
        and event.success is False
        and event.error == "No current project selected."
        for event in events
    )
