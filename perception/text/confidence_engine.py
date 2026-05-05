from __future__ import annotations

from dataclasses import dataclass

from perception.text.intent_models import ConfidenceLevel, ExtractedEntity


@dataclass(frozen=True, slots=True)
class ConfidenceThresholds:
    high: float = 0.8
    medium: float = 0.6
    low: float = 0.4


class ConfidenceEngine:
    """Combines classification and extraction signals into a deterministic confidence score."""

    def __init__(self, thresholds: ConfidenceThresholds | None = None) -> None:
        self._thresholds = thresholds or ConfidenceThresholds()

    def compute(self, *, classifier_confidence: float, entities: tuple[ExtractedEntity, ...]) -> float:
        base = max(0.0, min(1.0, classifier_confidence))
        entity_score = 0.3

        if entities:
            entity_score = sum(entity.confidence for entity in entities) / len(entities)
            entity_score = max(0.0, min(1.0, entity_score))

        combined = (base * 0.75) + (entity_score * 0.25)
        return round(max(0.0, min(1.0, combined)), 4)

    def level_for(self, score: float) -> ConfidenceLevel:
        if score >= self._thresholds.high:
            return ConfidenceLevel.HIGH
        if score >= self._thresholds.medium:
            return ConfidenceLevel.MEDIUM
        if score >= self._thresholds.low:
            return ConfidenceLevel.LOW
        return ConfidenceLevel.UNCERTAIN

    def evaluate(
        self,
        *,
        classifier_confidence: float,
        entities: tuple[ExtractedEntity, ...],
    ) -> tuple[float, ConfidenceLevel]:
        score = self.compute(classifier_confidence=classifier_confidence, entities=entities)
        return score, self.level_for(score)
