from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IntentPatternRule:
    intent_type: str
    patterns: tuple[re.Pattern[str], ...]
    base_confidence: float
    tags: tuple[str, ...] = ()


class IntentClassifier:
    """Rule-assisted deterministic classifier backed by a pattern registry."""

    def __init__(
        self,
        *,
        rules: tuple[IntentPatternRule, ...] | None = None,
        enabled_intent_families: tuple[str, ...] | None = None,
    ) -> None:
        self._rules = rules or _default_rules()
        self._enabled = set(enabled_intent_families or ())

    def classify(self, normalized_input: str) -> tuple[str, float, tuple[str, ...]]:
        scores: dict[str, float] = {}
        tags_by_intent: dict[str, set[str]] = {}

        for rule in self._rules:
            if self._enabled and rule.intent_type not in self._enabled:
                continue

            match_count = sum(1 for pattern in rule.patterns if pattern.search(normalized_input))
            if match_count == 0:
                continue

            confidence = min(1.0, rule.base_confidence + (match_count - 1) * 0.05)
            previous = scores.get(rule.intent_type, 0.0)
            scores[rule.intent_type] = max(previous, confidence)
            tags = tags_by_intent.setdefault(rule.intent_type, set())
            tags.update(rule.tags)

        if not scores:
            return "conversational.general", 0.35, ("fallback",)

        best_intent = max(scores.items(), key=lambda item: item[1])[0]
        return best_intent, scores[best_intent], tuple(sorted(tags_by_intent.get(best_intent, set())))


def _default_rules() -> tuple[IntentPatternRule, ...]:
    return (
        IntentPatternRule(
            intent_type="application.launch",
            patterns=(
                re.compile(r"\b(open|launch|start)\b"),
                re.compile(r"\b(app|application|program)\b"),
            ),
            base_confidence=0.78,
            tags=("application", "launch"),
        ),
        IntentPatternRule(
            intent_type="system.status",
            patterns=(
                re.compile(r"\b(status|health|state)\b"),
                re.compile(r"\b(system|laptop|computer|machine)\b"),
            ),
            base_confidence=0.72,
            tags=("system", "status"),
        ),
        IntentPatternRule(
            intent_type="system.performance",
            patterns=(
                re.compile(r"\b(slow|lag|sluggish|performance|optimize)\b"),
                re.compile(r"\b(cpu|memory|ram|disk|process)\b"),
            ),
            base_confidence=0.76,
            tags=("system", "performance"),
        ),
        IntentPatternRule(
            intent_type="file.search",
            patterns=(
                re.compile(r"\b(find|search|locate)\b"),
                re.compile(r"\b(file|folder|document|path)\b"),
            ),
            base_confidence=0.74,
            tags=("file", "search"),
        ),
        IntentPatternRule(
            intent_type="conversational.general",
            patterns=(
                re.compile(r"\b(hello|hi|thanks|help)\b"),
                re.compile(r"\b(can you|could you|please)\b"),
                re.compile(r"\b(explain|what is|what's|why|how does|how do)\b"),
            ),
            base_confidence=0.8,
            tags=("conversation",),
        ),
    )
