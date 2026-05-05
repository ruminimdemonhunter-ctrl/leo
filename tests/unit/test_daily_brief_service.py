from pathlib import Path

from core.events import EventBus
from intelligence.reasoning import daily_brief as daily_brief_module
from intelligence.reasoning.daily_brief import DailyBriefService
from memory.core import ConversationTurn, MemoryManager


def test_daily_brief_prefers_first_open_task_and_recent_notes(sandbox_tmp_path: Path) -> None:
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics", session_id="session-1")
    memory_manager.add_local_task("revise chemistry", session_id="session-2")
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
    service = DailyBriefService(memory_manager=memory_manager)

    brief = service.generate("session-1")

    assert brief.open_tasks[0].text == "revise chemistry"
    assert brief.recent_notes[0].text == "Remember LM Studio model config"
    assert brief.suggested_focus == "revise chemistry"
    assert brief.next_action == "Start with: revise chemistry"


def test_daily_brief_uses_note_when_no_open_tasks(sandbox_tmp_path: Path) -> None:
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_note("Review chapter outline", session_id="session-1")
    service = DailyBriefService(memory_manager=memory_manager)

    brief = service.generate("session-1")

    assert brief.suggested_focus == "Review this note: Review chapter outline"
    assert brief.next_action == "Turn one note into a task."
    assert brief.possible_blocker == "No clear task captured."


def test_daily_brief_handles_no_data(sandbox_tmp_path: Path) -> None:
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    service = DailyBriefService(memory_manager=memory_manager)

    brief = service.generate("session-1")

    assert brief.open_tasks == []
    assert brief.recent_notes == []
    assert brief.recent_conversation_turns == []
    assert brief.suggested_focus == "Create one clear task."
    assert brief.possible_blocker == "No clear task captured."
    assert brief.next_action == "Add one task with /task add <your task>"


def test_daily_brief_detects_many_open_tasks_and_failed_turns(sandbox_tmp_path: Path) -> None:
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    for index in range(6):
        memory_manager.add_local_task(f"task {index}", session_id="session-1")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="hello",
            source="interface.cli",
            success=False,
            error="offline",
        )
    )
    service = DailyBriefService(memory_manager=memory_manager)

    brief = service.generate("session-1")

    assert brief.possible_blocker == "You have many open tasks. Pick one and finish it first."


def test_daily_brief_detects_provider_issue_when_tasks_exist_and_failures_present(sandbox_tmp_path: Path) -> None:
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    memory_manager.add_local_task("study physics", session_id="session-1")
    memory_manager.persist_conversation_turn(
        ConversationTurn.create(
            session_id="session-1",
            user_message="hello",
            source="interface.cli",
            success=False,
            error="offline",
        )
    )
    service = DailyBriefService(memory_manager=memory_manager)

    brief = service.generate("session-1")

    assert brief.possible_blocker == "Provider or connectivity issues may exist."


def test_daily_brief_env_limits_and_invalid_values(monkeypatch, sandbox_tmp_path: Path) -> None:
    memory_manager = MemoryManager(EventBus(), sqlite_path=sandbox_tmp_path / "leo.sqlite3")
    for index in range(8):
        memory_manager.add_local_task(f"task {index}", session_id="session-1")
        memory_manager.add_note(f"note {index}", session_id="session-1")
        memory_manager.persist_conversation_turn(
            ConversationTurn.create(
                session_id="session-1",
                user_message=f"topic {index}",
                assistant_response="reply",
                source="interface.cli",
                success=True,
            )
        )
    service = DailyBriefService(memory_manager=memory_manager)

    monkeypatch.setenv("LEO_BRIEF_TASK_LIMIT", "3")
    monkeypatch.setenv("LEO_BRIEF_NOTE_LIMIT", "2")
    monkeypatch.setenv("LEO_BRIEF_CONVERSATION_LIMIT", "4")
    brief = service.generate("session-1")
    assert len(brief.open_tasks) == 3
    assert len(brief.recent_notes) == 2
    assert len(brief.recent_conversation_turns) == 4

    monkeypatch.setenv("LEO_BRIEF_TASK_LIMIT", "nope")
    monkeypatch.setenv("LEO_BRIEF_NOTE_LIMIT", "0")
    monkeypatch.setenv("LEO_BRIEF_CONVERSATION_LIMIT", "-1")
    assert daily_brief_module.get_daily_brief_task_limit() == 5
    assert daily_brief_module.get_daily_brief_note_limit() == 5
    assert daily_brief_module.get_daily_brief_conversation_limit() == 5
