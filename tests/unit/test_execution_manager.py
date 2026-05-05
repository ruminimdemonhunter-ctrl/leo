from core.events import EventBus
from core.shared.enums import EventType
from execution.adapters.conversation_adapter import ConversationAdapter
from execution.adapters.refusal_adapter import REFUSAL_MESSAGE
from execution.core.action_request import ActionRequest, ActionRiskLevel
from execution.core.execution_manager import ExecutionManager


def test_execution_manager_blocks_restricted_action_and_publishes_events() -> None:
    bus = EventBus()
    seen: list[str] = []
    bus.register(EventType.ACTION_REQUESTED.value, lambda _: seen.append("requested"))
    bus.register(EventType.ACTION_VALIDATED.value, lambda _: seen.append("validated"))
    bus.register(EventType.ACTION_BLOCKED.value, lambda _: seen.append("blocked"))
    bus.register(EventType.ACTION_VERIFIED.value, lambda _: seen.append("verified"))

    manager = ExecutionManager(bus)
    action = ActionRequest.create(
        action_type="shell.execute",
        target="dir",
        risk_level=ActionRiskLevel.DANGEROUS,
    )

    result = manager.execute(action)

    assert not result.success
    assert result.metadata.get("blocked") is True
    assert result.verification_status.value == "blocked"
    assert seen == ["requested", "validated", "blocked", "verified"]


def test_execution_manager_executes_safe_action() -> None:
    bus = EventBus()
    manager = ExecutionManager(bus)
    action = ActionRequest.create(
        action_type="process.inspect",
        target="system",
        risk_level=ActionRiskLevel.SAFE,
    )

    result = manager.execute(action)

    assert result.metadata.get("blocked") is False
    assert result.verification_status.value in {"passed", "failed"}


def test_execution_manager_blocks_when_confirmation_required() -> None:
    bus = EventBus()
    manager = ExecutionManager(bus)
    action = ActionRequest.create(
        action_type="application.launch",
        target="python",
        risk_level=ActionRiskLevel.WARNING,
    )

    result = manager.execute(action)

    assert not result.success
    assert result.metadata.get("blocked") is True
    assert result.error == "Action requires explicit confirmation"


class _ConversationProvider:
    def generate_response(self, messages: list[dict[str, str]], temperature: float = 0.7, max_tokens: int = 800) -> str:
        _ = messages
        _ = temperature
        _ = max_tokens
        return "Hello from LM Studio"


def test_execution_manager_routes_conversation_requests() -> None:
    bus = EventBus()
    manager = ExecutionManager(
        bus,
        conversation_adapter=ConversationAdapter(provider=_ConversationProvider()),
    )
    action = ActionRequest.create(
        action_type="conversation.respond",
        target="hello",
        risk_level=ActionRiskLevel.SAFE,
    )

    result = manager.execute(action)

    assert result.success
    assert result.output["response"] == "Hello from LM Studio"


def test_execution_manager_routes_refused_action_requests_locally() -> None:
    bus = EventBus()
    manager = ExecutionManager(bus)
    action = ActionRequest.create(
        action_type="system.action_refused",
        target="open Chrome",
        risk_level=ActionRiskLevel.SAFE,
    )

    result = manager.execute(action)

    assert result.success
    assert result.output["response"] == REFUSAL_MESSAGE
    assert result.output["provider"] == "local"
    assert result.output["model"] == "safe-intent-boundary"
