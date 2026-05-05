from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class WebResearchPlan:
    research_plan_id: str
    original_request: str
    interpreted_question: str
    search_queries: tuple[str, ...]
    source_requirements: tuple[str, ...]
    expected_answer_type: str
    safety_notes: tuple[str, ...]
    created_at: datetime


class WebResearchPlanner:
    """Builds safe, structured research plans without accessing the web."""

    def create_plan(self, request: str) -> WebResearchPlan:
        normalized_request = " ".join(request.strip().split())
        lower_request = normalized_request.lower()

        if "weather" in lower_request:
            expected_answer_type = "weather"
            interpreted_question = self._strip_prefix(normalized_request, prefixes=("check", "what is", "what's"))
            search_queries = (
                normalized_request,
                f"{interpreted_question} forecast today",
                f"{interpreted_question} weather official forecast",
            )
            source_requirements = (
                "Must use fresh source.",
                "Prefer official weather sources.",
            )
        elif any(token in lower_request for token in ("latest", "today", "current", "newest")):
            expected_answer_type = "current_info"
            interpreted_question = normalized_request
            search_queries = (
                normalized_request,
                f"{normalized_request} official",
                f"{normalized_request} release notes",
            )
            source_requirements = (
                "Must use fresh source.",
                "Prefer official or primary sources when available.",
            )
        elif any(token in lower_request for token in ("setup", "install", "troubleshoot", "error", "fix")):
            expected_answer_type = "troubleshooting"
            interpreted_question = normalized_request
            search_queries = (
                normalized_request,
                f"{normalized_request} official docs",
                f"{normalized_request} troubleshooting guide",
            )
            source_requirements = (
                "Official docs preferred.",
                "Prefer primary troubleshooting references.",
            )
        elif any(token in lower_request for token in ("vs", "compare", "difference between")):
            expected_answer_type = "comparison"
            interpreted_question = normalized_request
            search_queries = (
                normalized_request,
                f"{normalized_request} official docs comparison",
                f"{normalized_request} pros cons",
            )
            source_requirements = (
                "Prefer primary sources for claims.",
                "Cross-check multiple reputable sources.",
            )
        elif any(token in lower_request for token in ("birthday", "who is", "what is", "when is")):
            expected_answer_type = "factual"
            interpreted_question = normalized_request
            search_queries = (
                normalized_request,
                f"{normalized_request} biography",
                f"{normalized_request} reputable source",
            )
            source_requirements = ("Use reputable sources.",)
        else:
            expected_answer_type = "unknown"
            interpreted_question = normalized_request
            search_queries = (
                normalized_request,
                f"{normalized_request} official source",
            )
            source_requirements = ("Prefer reputable sources.",)

        return WebResearchPlan(
            research_plan_id=str(uuid4()),
            original_request=normalized_request,
            interpreted_question=interpreted_question,
            search_queries=_dedupe_queries(search_queries)[:3],
            source_requirements=tuple(source_requirements),
            expected_answer_type=expected_answer_type,
            safety_notes=(
                "This is a planning-only research step.",
                "No web access or browser automation will occur until a later explicit execution feature exists.",
            ),
            created_at=datetime.now(UTC),
        )

    @staticmethod
    def _strip_prefix(text: str, *, prefixes: tuple[str, ...]) -> str:
        lower = text.lower()
        for prefix in prefixes:
            token = prefix + " "
            if lower.startswith(token):
                return text[len(token) :].strip()
        return text


def _dedupe_queries(queries: tuple[str, ...]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for query in queries:
        normalized = " ".join(query.strip().split())
        if not normalized or normalized.lower() in seen:
            continue
        seen.add(normalized.lower())
        ordered.append(normalized)
    return tuple(ordered)
