from __future__ import annotations

import re

from core.shared.types import JSONDict


class OCRProcessor:
    """Placeholder OCR processor with normalization and confidence metadata."""

    def extract_text(self, text_hint: str | None, *, confidence_hint: float | None = None) -> JSONDict:
        raw_text = text_hint or ""
        normalized = self.normalize_text(raw_text)
        confidence = confidence_hint if confidence_hint is not None else (0.75 if normalized else 0.0)

        return {
            "raw_text": raw_text,
            "normalized_text": normalized,
            "confidence": float(confidence),
            "provider": "placeholder.ocr",
        }

    @staticmethod
    def normalize_text(text: str) -> str:
        text = text.replace("\r\n", "\n")
        lines = [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]
        cleaned = "\n".join(line for line in lines if line)
        return cleaned.strip()
