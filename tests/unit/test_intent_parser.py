from core.events import EventBus
from core.shared.enums import EventType
from perception.text.intent_models import ConfidenceLevel
from perception.text.intent_parser import IntentParser


def test_intent_parser_handles_malformed_request() -> None:
    event_bus = EventBus()
    observed: list[str] = []
    event_bus.register(EventType.REQUEST_NORMALIZED.value, lambda _: observed.append("normalized"))
    event_bus.register(EventType.INTENT_CLASSIFIED.value, lambda _: observed.append("classified"))
    event_bus.register(EventType.ENTITIES_EXTRACTED.value, lambda _: observed.append("entities"))
    event_bus.register(EventType.GOAL_MAPPED.value, lambda _: observed.append("goal"))

    parser = IntentParser(event_bus)

    parsed = parser.parse("   ???   ")

    assert parsed.normalized_input == "?"
    assert parsed.intent.intent_type == "conversational.general"
    assert parsed.confidence_level in {ConfidenceLevel.LOW, ConfidenceLevel.UNCERTAIN}
    assert observed == ["normalized", "classified", "entities", "goal"]
