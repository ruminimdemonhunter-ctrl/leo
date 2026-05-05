from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class NormalizationRules:
    lowercase: bool = True
    collapse_whitespace: bool = True
    normalize_punctuation: bool = True


class RequestNormalizer:
    """Applies deterministic request normalization while preserving raw input externally."""

    _PUNCT_MAP = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
    }

    def __init__(self, rules: NormalizationRules | None = None) -> None:
        self._rules = rules or NormalizationRules()

    def normalize(self, request: str) -> str:
        text = request

        if self._rules.normalize_punctuation:
            for source, target in self._PUNCT_MAP.items():
                text = text.replace(source, target)
            text = re.sub(r"([!?.,;:]){2,}", r"\1", text)
            text = re.sub(r"\s+([!?.,;:])", r"\1", text)

        if self._rules.collapse_whitespace:
            text = re.sub(r"\s+", " ", text).strip()

        if self._rules.lowercase:
            text = text.lower()

        return text
