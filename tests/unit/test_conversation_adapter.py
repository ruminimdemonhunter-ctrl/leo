import logging

from core.shared.assistant_identity import AssistantIdentity
from execution.adapters.conversation_adapter import ConversationAdapter
from execution.core.action_request import ActionRequest
from memory.core.conversation_memory import ConversationTurn


class _FakeProvider:
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    def generate_response(self, messages: list[dict[str, str]], temperature: float = 0.7, max_tokens: int = 800) -> str:
        _ = temperature
        _ = max_tokens
        self.messages = messages
        return "Hello! How can I help you today?"


def test_conversation_adapter_returns_model_text() -> None:
    provider = _FakeProvider()
    adapter = ConversationAdapter(provider=provider)
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="hello",
    )

    result = adapter.execute(action)

    assert result["response"] == "Hello! How can I help you today?"
    assert provider.messages[0]["role"] == "system"
    assert provider.messages[1]["content"] == "hello"


def test_conversation_adapter_uses_loaded_system_prompt() -> None:
    provider = _FakeProvider()
    identity = AssistantIdentity(
        name="LEO",
        role="test role",
        mode="conversation_only",
        system_prompt="Configured prompt.",
        source_path="configs/assistant_identity.yaml",
        fallback_used=False,
    )
    adapter = ConversationAdapter(provider=provider, assistant_identity=identity)
    action = ActionRequest.create(action_type="conversation.respond", target="hello")

    adapter.execute(action)

    assert provider.messages[0] == {"role": "system", "content": "Configured prompt."}


def test_conversation_adapter_includes_recent_successful_turns_in_order(monkeypatch) -> None:
    class _HistoryReader:
        def get_turns_by_session(self, session_id: str, limit: int = 20):
            assert session_id == "session-1"
            assert limit == 10
            return [
                ConversationTurn.create(
                    session_id="session-1",
                    user_message="second",
                    assistant_response="two",
                    source="interface.cli",
                    success=True,
                ),
                ConversationTurn.create(
                    session_id="session-1",
                    user_message="first",
                    assistant_response="one",
                    source="interface.cli",
                    success=True,
                ),
            ]

    monkeypatch.delenv("LEO_CONVERSATION_CONTEXT_LIMIT", raising=False)
    provider = _FakeProvider()
    adapter = ConversationAdapter(provider=provider, history_reader=_HistoryReader())
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="current",
        parameters={"session_id": "session-1", "source": "interface.cli"},
    )

    adapter.execute(action)

    assert provider.messages == [
        {"role": "system", "content": adapter._assistant_identity.system_prompt},
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "one"},
        {"role": "user", "content": "second"},
        {"role": "assistant", "content": "two"},
        {"role": "user", "content": "current"},
    ]


def test_conversation_adapter_excludes_failed_and_empty_turns() -> None:
    class _HistoryReader:
        def get_turns_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            _ = limit
            return [
                ConversationTurn.create(
                    session_id="session-1",
                    user_message="kept",
                    assistant_response="stored",
                    source="interface.cli",
                    success=True,
                ),
                ConversationTurn.create(
                    session_id="session-1",
                    user_message="empty",
                    assistant_response="   ",
                    source="interface.cli",
                    success=True,
                ),
                ConversationTurn.create(
                    session_id="session-1",
                    user_message="failed",
                    assistant_response="bad",
                    source="interface.cli",
                    success=False,
                ),
            ]

    provider = _FakeProvider()
    adapter = ConversationAdapter(provider=provider, history_reader=_HistoryReader())
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="current",
        parameters={"session_id": "session-1", "source": "interface.cli"},
    )

    adapter.execute(action)

    assert provider.messages == [
        {"role": "system", "content": adapter._assistant_identity.system_prompt},
        {"role": "user", "content": "kept"},
        {"role": "assistant", "content": "stored"},
        {"role": "user", "content": "current"},
    ]


def test_conversation_adapter_respects_context_limit(monkeypatch) -> None:
    class _HistoryReader:
        def __init__(self) -> None:
            self.limit = None

        def get_turns_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            self.limit = limit
            return []

    monkeypatch.setenv("LEO_CONVERSATION_CONTEXT_LIMIT", "3")
    reader = _HistoryReader()
    adapter = ConversationAdapter(provider=_FakeProvider(), history_reader=reader)
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="current",
        parameters={"session_id": "session-1"},
    )

    adapter.execute(action)

    assert reader.limit == 3


def test_invalid_context_limit_falls_back_to_ten(monkeypatch) -> None:
    class _HistoryReader:
        def __init__(self) -> None:
            self.limit = None

        def get_turns_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            self.limit = limit
            return []

    monkeypatch.setenv("LEO_CONVERSATION_CONTEXT_LIMIT", "invalid")
    reader = _HistoryReader()
    adapter = ConversationAdapter(provider=_FakeProvider(), history_reader=reader)
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="current",
        parameters={"session_id": "session-1"},
    )

    adapter.execute(action)

    assert reader.limit == 10


def test_history_read_failure_does_not_prevent_response_generation(monkeypatch, caplog) -> None:
    class _HistoryReader:
        def get_turns_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            _ = limit
            raise RuntimeError("db locked")

    monkeypatch.delenv("LEO_CONVERSATION_CONTEXT_LIMIT", raising=False)
    provider = _FakeProvider()
    adapter = ConversationAdapter(provider=provider, history_reader=_HistoryReader())
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="current",
        parameters={"session_id": "session-1"},
    )

    caplog.set_level(logging.WARNING)
    result = adapter.execute(action)

    assert result["response"] == "Hello! How can I help you today?"
    assert provider.messages == [
        {"role": "system", "content": adapter._assistant_identity.system_prompt},
        {"role": "user", "content": "current"},
    ]
    assert "Failed to load conversation history" in caplog.text


def test_current_user_message_appears_exactly_once() -> None:
    class _HistoryReader:
        def get_turns_by_session(self, session_id: str, limit: int = 20):
            _ = session_id
            _ = limit
            return [
                ConversationTurn.create(
                    session_id="session-1",
                    user_message="earlier",
                    assistant_response="reply",
                    source="interface.cli",
                    success=True,
                )
            ]

    provider = _FakeProvider()
    adapter = ConversationAdapter(provider=provider, history_reader=_HistoryReader())
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="current",
        parameters={"session_id": "session-1"},
    )

    adapter.execute(action)

    current_messages = [message for message in provider.messages if message["role"] == "user" and message["content"] == "current"]
    assert len(current_messages) == 1
