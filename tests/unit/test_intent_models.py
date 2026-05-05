from perception.text.intent_models import ConfidenceLevel, Intent, ParsedRequest


def test_intent_and_parsed_request_serialization_roundtrip() -> None:
    intent = Intent.create(
        intent_type="system.status",
        confidence=0.7,
        entities=(),
        raw_input="status",
        normalized_input="status",
        tags=("system",),
    )

    restored_intent = Intent.from_dict(intent.to_dict())
    assert restored_intent == intent

    parsed = ParsedRequest.create(
        raw_input="status",
        normalized_input="status",
        intent=intent,
        goal={"goal_type": "system.status.summary", "required_context": []},
        confidence_level=ConfidenceLevel.MEDIUM,
    )

    restored_parsed = ParsedRequest.from_dict(parsed.to_dict())
    assert restored_parsed == parsed
