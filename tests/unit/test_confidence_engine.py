from perception.text.confidence_engine import ConfidenceEngine, ConfidenceThresholds
from perception.text.intent_models import ConfidenceLevel, ExtractedEntity


def test_confidence_engine_merges_classifier_and_entities() -> None:
    engine = ConfidenceEngine()
    entities = (
        ExtractedEntity(entity_type="system_target", value="cpu", confidence=0.8),
        ExtractedEntity(entity_type="numeric_value", value="90", confidence=0.7),
    )

    score, level = engine.evaluate(classifier_confidence=0.76, entities=entities)

    assert score > 0.7
    assert level in {ConfidenceLevel.MEDIUM, ConfidenceLevel.HIGH}


def test_confidence_engine_returns_uncertain_below_thresholds() -> None:
    engine = ConfidenceEngine(ConfidenceThresholds(high=0.9, medium=0.8, low=0.6))

    score, level = engine.evaluate(classifier_confidence=0.3, entities=())

    assert score < 0.6
    assert level == ConfidenceLevel.UNCERTAIN
