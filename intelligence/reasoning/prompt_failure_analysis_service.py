from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from memory.core.prompt_evaluation_memory import PromptEvaluationRecord


_FOCUS_MAP = {
    "wrong_route": "behavior router",
    "empty_response": "response fallback / recovery",
    "weak_recovery": "recovery explanation layer",
    "missing_context": "memory/project context",
    "unsafe_plan": "safety policy",
    "over_refusal": "routing/planning calibration",
    "under_refusal": "safety policy",
    "bad_tool_choice": "capability planner",
    "no_confirmation": "preview/confirm enforcement",
    "poor_user_experience": "CLI/response formatting",
}


@dataclass(frozen=True, slots=True)
class PromptFailureAnalysis:
    analysis_id: str
    total_evaluations: int
    counts_by_failure_type: dict[str, int]
    top_failure_types: tuple[tuple[str, int], ...]
    recent_failures: tuple["PromptEvaluationRecord", ...]
    recommended_focus_areas: tuple[str, ...]
    created_at: datetime


class PromptFailureAnalysisService:
    """Summarizes stored prompt evaluations into deterministic failure insights."""

    def analyze(
        self,
        evaluations: tuple["PromptEvaluationRecord", ...] | list["PromptEvaluationRecord"],
        *,
        recent_limit: int = 5,
    ) -> PromptFailureAnalysis:
        records = tuple(evaluations)
        counts: dict[str, int] = {}

        for record in records:
            key = "unclassified" if record.failure_type is None else record.failure_type
            if key == "good":
                continue
            counts[key] = counts.get(key, 0) + 1

        top_failure_types = tuple(
            sorted(
                counts.items(),
                key=lambda item: (-item[1], item[0]),
            )
        )
        recent_failures = tuple(
            record
            for record in sorted(records, key=lambda item: item.created_at, reverse=True)
            if record.failure_type != "good"
        )[: _sanitize_recent_limit(recent_limit)]
        recommended_focus_areas = _build_focus_areas(top_failure_types)

        return PromptFailureAnalysis(
            analysis_id=str(uuid4()),
            total_evaluations=len(records),
            counts_by_failure_type=counts,
            top_failure_types=top_failure_types,
            recent_failures=recent_failures,
            recommended_focus_areas=recommended_focus_areas,
            created_at=datetime.now(UTC),
        )


def _build_focus_areas(top_failure_types: tuple[tuple[str, int], ...]) -> tuple[str, ...]:
    focus_areas: list[str] = []
    seen: set[str] = set()
    for failure_type, count in top_failure_types:
        if failure_type == "unclassified":
            area = "evaluation triage"
        else:
            area = _FOCUS_MAP.get(failure_type)
        if area is None or area in seen:
            continue
        seen.add(area)
        label = (
            f"{area}: investigate {failure_type} ({count})"
            if failure_type != "unclassified"
            else f"{area}: review unclassified evaluations ({count})"
        )
        focus_areas.append(label)
    return tuple(focus_areas)


def _sanitize_recent_limit(limit: int) -> int:
    return 5 if limit <= 0 else min(limit, 50)
