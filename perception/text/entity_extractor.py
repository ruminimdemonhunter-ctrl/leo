from __future__ import annotations

import re
from dataclasses import dataclass

from perception.text.intent_models import ExtractedEntity


@dataclass(frozen=True, slots=True)
class EntityRule:
    entity_type: str
    pattern: re.Pattern[str]
    confidence: float
    value_group: int = 0


class EntityExtractor:
    """Regex-based entity extraction for early semantic structure."""

    def __init__(self, rules: tuple[EntityRule, ...] | None = None) -> None:
        self._rules = rules or _default_rules()

    def extract(self, normalized_input: str) -> tuple[ExtractedEntity, ...]:
        entities: list[ExtractedEntity] = []
        seen: set[tuple[str, int, int]] = set()

        for rule in self._rules:
            for match in rule.pattern.finditer(normalized_input):
                value = match.group(rule.value_group)
                key = (rule.entity_type, match.start(), match.end())
                if key in seen:
                    continue
                seen.add(key)

                entities.append(
                    ExtractedEntity(
                        entity_type=rule.entity_type,
                        value=value,
                        confidence=rule.confidence,
                        start_index=match.start(),
                        end_index=match.end(),
                        normalized_value=_normalized_value(rule.entity_type, value),
                    )
                )

        return tuple(entities)


def _normalized_value(entity_type: str, value: str) -> str:
    if entity_type == "numeric_value":
        return str(float(value)) if "." in value else str(int(value))
    return value.lower()


def _default_rules() -> tuple[EntityRule, ...]:
    return (
        EntityRule(
            entity_type="application_name",
            pattern=re.compile(r"\b(?:open|launch|start)\s+([a-zA-Z0-9_.-]+)\b"),
            confidence=0.82,
            value_group=1,
        ),
        EntityRule(
            entity_type="file_reference",
            pattern=re.compile(r"\b(?:[a-zA-Z]:\\[^\s]+|[^\s]+\.(?:txt|md|pdf|docx|xlsx|py|json|yaml|yml))\b"),
            confidence=0.86,
        ),
        EntityRule(
            entity_type="system_target",
            pattern=re.compile(r"\b(cpu|memory|ram|disk|battery|network|process(?:es)?)\b"),
            confidence=0.78,
            value_group=1,
        ),
        EntityRule(
            entity_type="numeric_value",
            pattern=re.compile(r"\b(\d+(?:\.\d+)?)\b"),
            confidence=0.7,
            value_group=1,
        ),
    )
