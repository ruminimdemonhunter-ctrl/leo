import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from memory.core.conversation_memory import ConversationTurn
from memory.repositories import ConversationRepository


def test_conversation_repository_creates_table(sandbox_tmp_path: Path) -> None:
    db_path = sandbox_tmp_path / "leo.sqlite3"
    ConversationRepository(db_path)

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'conversation_turns'"
        ).fetchone()

    assert row is not None
    assert row[0] == "conversation_turns"


def test_successful_conversation_turn_persistence(sandbox_tmp_path: Path) -> None:
    repo = ConversationRepository(sandbox_tmp_path / "leo.sqlite3")
    turn = ConversationTurn.create(
        session_id="session-1",
        user_message="hello",
        assistant_response="Hi there",
        source="interface.cli",
        provider="lmstudio",
        model="local-model",
        success=True,
    )

    repo.persist(turn)

    stored = repo.get_turns_by_session("session-1", limit=1)[0]
    assert stored.user_message == "hello"
    assert stored.assistant_response == "Hi there"
    assert stored.provider == "lmstudio"
    assert stored.model == "local-model"
    assert stored.success is True
    assert stored.error is None


def test_failed_conversation_turn_persistence(sandbox_tmp_path: Path) -> None:
    repo = ConversationRepository(sandbox_tmp_path / "leo.sqlite3")
    turn = ConversationTurn.create(
        session_id="session-1",
        user_message="hello",
        source="interface.cli",
        provider="lmstudio",
        success=False,
        error="LEO could not reach LM Studio.",
    )

    repo.persist(turn)

    stored = repo.get_turns_by_session("session-1", limit=1)[0]
    assert stored.assistant_response is None
    assert stored.success is False
    assert stored.error == "LEO could not reach LM Studio."


def test_get_recent_turns_returns_newest_first(sandbox_tmp_path: Path) -> None:
    repo = ConversationRepository(sandbox_tmp_path / "leo.sqlite3")
    older = ConversationTurn.create(
        session_id="session-1",
        user_message="first",
        assistant_response="one",
        source="interface.cli",
        success=True,
        created_at=datetime(2026, 5, 4, 10, 20, 30, tzinfo=UTC),
    )
    newer = ConversationTurn.create(
        session_id="session-2",
        user_message="second",
        assistant_response="two",
        source="interface.cli",
        success=True,
        created_at=datetime(2026, 5, 4, 10, 21, 30, tzinfo=UTC),
    )
    repo.persist(older)
    repo.persist(newer)

    recent = repo.get_recent_turns(limit=2)

    assert [turn.user_message for turn in recent] == ["second", "first"]


def test_get_turns_by_session_returns_only_that_session(sandbox_tmp_path: Path) -> None:
    repo = ConversationRepository(sandbox_tmp_path / "leo.sqlite3")
    repo.persist(
        ConversationTurn.create(
            session_id="session-1",
            user_message="keep me",
            assistant_response="stored",
            source="interface.cli",
            success=True,
        )
    )
    repo.persist(
        ConversationTurn.create(
            session_id="session-2",
            user_message="skip me",
            assistant_response="stored",
            source="interface.cli",
            success=True,
        )
    )

    turns = repo.get_turns_by_session("session-1")

    assert len(turns) == 1
    assert turns[0].session_id == "session-1"
    assert turns[0].user_message == "keep me"


def test_list_sessions_returns_newest_first_and_respects_limit(sandbox_tmp_path: Path) -> None:
    repo = ConversationRepository(sandbox_tmp_path / "leo.sqlite3")
    repo.persist(
        ConversationTurn.create(
            session_id="older",
            user_message="older",
            assistant_response="reply",
            source="interface.cli",
            success=True,
            created_at=datetime(2026, 5, 4, 8, 10, 0, tzinfo=UTC),
        )
    )
    repo.persist(
        ConversationTurn.create(
            session_id="newer",
            user_message="newer",
            assistant_response="reply",
            source="interface.cli",
            success=True,
            created_at=datetime(2026, 5, 4, 9, 25, 0, tzinfo=UTC),
        )
    )

    sessions = repo.list_sessions(limit=1)

    assert len(sessions) == 1
    assert sessions[0]["session_id"] == "newer"


def test_clear_session_deletes_only_target_session(sandbox_tmp_path: Path) -> None:
    repo = ConversationRepository(sandbox_tmp_path / "leo.sqlite3")
    repo.persist(
        ConversationTurn.create(
            session_id="session-1",
            user_message="one",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    repo.persist(
        ConversationTurn.create(
            session_id="session-1",
            user_message="two",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )
    repo.persist(
        ConversationTurn.create(
            session_id="session-2",
            user_message="other",
            assistant_response="reply",
            source="interface.cli",
            success=True,
        )
    )

    deleted = repo.clear_session("session-1")

    assert deleted == 2
    assert repo.get_turns_by_session("session-1") == ()
    assert len(repo.get_turns_by_session("session-2")) == 1
