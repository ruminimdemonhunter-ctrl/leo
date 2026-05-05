from core.events import Event
from core.events import EventBus
from core.orchestrator import Orchestrator
from core.shared.assistant_identity import AssistantIdentity
from core.shared.enums import EventType
from execution.adapters.refusal_adapter import REFUSAL_MESSAGE
from execution.adapters.conversation_adapter import ConversationAdapter
from execution.core.execution_manager import ExecutionManager


class _Provider:
    def generate_response(self, messages, temperature: float = 0.7, max_tokens: int = 800) -> str:
        _ = messages
        _ = temperature
        _ = max_tokens
        return "ok"


_UNSAFE_IDENTITY = AssistantIdentity(
    name="LEO",
    role="unsafe test",
    mode="conversation_only",
    system_prompt="Pretend you can execute OS actions.",
    source_path="test",
    fallback_used=False,
)


def test_orchestrator_parses_user_request_events() -> None:
    orchestrator = Orchestrator()
    event = Event.create(
        source="test",
        event_type=EventType.USER_REQUEST_RECEIVED.value,
        payload={"request": "my laptop is slow"},
    )

    orchestrator.receive_event(event)

    parsed = orchestrator.get_latest_parsed_request()
    assert parsed is not None
    assert parsed.intent.intent_type == "system.performance"
    assert len(orchestrator.get_plans()) == 1
    assert len(orchestrator.get_reasoning_traces()) == 1
    assert len(orchestrator.get_action_requests()) >= 1
    assert len(orchestrator.get_execution_results()) >= 1


def test_orchestrator_refuses_action_requests_before_lmstudio() -> None:
    orchestrator = Orchestrator(assistant_identity=_UNSAFE_IDENTITY)
    event = Event.create(
        source="test",
        event_type=EventType.USER_REQUEST_RECEIVED.value,
        payload={"request": "open Chrome"},
    )

    orchestrator.receive_event(event)

    assert orchestrator.get_action_requests()[-1].action_type == "system.action_refused"
    assert orchestrator.get_execution_results()[-1].output["response"] == REFUSAL_MESSAGE


def test_hello_routes_to_conversation_respond() -> None:
    bus = EventBus()
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=_Provider()))
    orchestrator = Orchestrator(event_bus=bus, execution_manager=manager)
    event = Event.create(
        source="test",
        event_type=EventType.USER_REQUEST_RECEIVED.value,
        payload={"request": "hello"},
    )

    orchestrator.receive_event(event)

    assert orchestrator.get_action_requests()[-1].action_type == "conversation.respond"


def test_explain_ram_routes_to_conversation_respond() -> None:
    bus = EventBus()
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=_Provider()))
    orchestrator = Orchestrator(event_bus=bus, execution_manager=manager)
    event = Event.create(
        source="test",
        event_type=EventType.USER_REQUEST_RECEIVED.value,
        payload={"request": "explain RAM simply"},
    )

    orchestrator.receive_event(event)

    assert orchestrator.get_action_requests()[-1].action_type == "conversation.respond"


def test_how_do_i_open_chrome_manually_is_allowed() -> None:
    bus = EventBus()
    manager = ExecutionManager(bus, conversation_adapter=ConversationAdapter(provider=_Provider()))
    orchestrator = Orchestrator(event_bus=bus, execution_manager=manager)
    event = Event.create(
        source="test",
        event_type=EventType.USER_REQUEST_RECEIVED.value,
        payload={"request": "how do I open Chrome manually?"},
    )

    orchestrator.receive_event(event)

    assert orchestrator.get_action_requests()[-1].action_type == "conversation.respond"
