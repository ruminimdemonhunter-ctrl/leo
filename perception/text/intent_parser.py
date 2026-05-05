from __future__ import annotations

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict
from perception.text.confidence_engine import ConfidenceEngine, ConfidenceThresholds
from perception.text.entity_extractor import EntityExtractor
from perception.text.goal_mapper import GoalMapper
from perception.text.intent_classifier import IntentClassifier
from perception.text.intent_models import Intent, ParsedRequest
from perception.text.request_normalizer import NormalizationRules, RequestNormalizer


class IntentParser:
    """Deterministic semantic parsing pipeline for user requests."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        normalizer: RequestNormalizer | None = None,
        classifier: IntentClassifier | None = None,
        entity_extractor: EntityExtractor | None = None,
        confidence_engine: ConfidenceEngine | None = None,
        goal_mapper: GoalMapper | None = None,
        normalization_rules: NormalizationRules | None = None,
        enabled_intent_families: tuple[str, ...] | None = None,
        confidence_thresholds: ConfidenceThresholds | None = None,
    ) -> None:
        self._event_bus = event_bus
        self._normalizer = normalizer or RequestNormalizer(normalization_rules)
        self._classifier = classifier or IntentClassifier(enabled_intent_families=enabled_intent_families)
        self._entity_extractor = entity_extractor or EntityExtractor()
        self._confidence_engine = confidence_engine or ConfidenceEngine(confidence_thresholds)
        self._goal_mapper = goal_mapper or GoalMapper()

    def parse(self, raw_input: str) -> ParsedRequest:
        normalized_input = self._normalizer.normalize(raw_input)
        self._dispatch(
            event_type=EventType.REQUEST_NORMALIZED.value,
            payload={"raw_input": raw_input, "normalized_input": normalized_input},
        )

        intent_type, classifier_confidence, classifier_tags = self._classifier.classify(normalized_input)
        self._dispatch(
            event_type=EventType.INTENT_CLASSIFIED.value,
            payload={
                "intent_type": intent_type,
                "classifier_confidence": classifier_confidence,
                "normalized_input": normalized_input,
                "tags": list(classifier_tags),
            },
        )

        entities = self._entity_extractor.extract(normalized_input)
        self._dispatch(
            event_type=EventType.ENTITIES_EXTRACTED.value,
            payload={
                "normalized_input": normalized_input,
                "entities": [entity.to_dict() for entity in entities],
            },
        )

        confidence, confidence_level = self._confidence_engine.evaluate(
            classifier_confidence=classifier_confidence,
            entities=entities,
        )

        intent = Intent.create(
            intent_type=intent_type,
            confidence=confidence,
            entities=entities,
            raw_input=raw_input,
            normalized_input=normalized_input,
            tags=classifier_tags,
        )

        goal = self._goal_mapper.map_intent(intent)
        self._dispatch(
            event_type=EventType.GOAL_MAPPED.value,
            payload={
                "intent_id": intent.intent_id,
                "intent_type": intent.intent_type,
                "goal": goal,
            },
        )

        return ParsedRequest.create(
            raw_input=raw_input,
            normalized_input=normalized_input,
            intent=intent,
            goal=goal,
            confidence_level=confidence_level,
        )

    def _dispatch(self, *, event_type: str, payload: JSONDict) -> None:
        event = Event.create(
            source="perception.intent_parser",
            event_type=event_type,
            payload=payload,
        )
        self._event_bus.dispatch(event)
