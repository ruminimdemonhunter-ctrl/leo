from __future__ import annotations

from dataclasses import dataclass
import os
import re
import string

from memory.core import LocalTask, NoteEntry

_BROAD_WORDS = {
    "study",
    "revise",
    "work",
    "project",
    "coding",
    "exam",
    "homework",
    "research",
}

_TIME_PATTERNS = (
    re.compile(r"\bat\s+\d{1,2}(:\d{2})?\b"),
    re.compile(r"\b\d{1,2}(:\d{2})?\s?(am|pm)\b"),
    re.compile(r"\b(today|tomorrow|morning|evening|night)\b"),
)


@dataclass(frozen=True, slots=True)
class TaskAnalysis:
    total_open_tasks: int
    duplicate_groups: list[list[str]]
    vague_tasks: list[str]
    time_related_tasks: list[str]
    suggested_focus: str
    possible_blocker: str
    suggested_plan: list[str]
    generated_by: str


@dataclass(frozen=True, slots=True)
class DuplicateCleanupGroup:
    keep_task_id: str
    keep_text: str
    remove_task_ids: list[str]
    remove_texts: list[str]


class TaskReasoner:
    """Deterministic local reasoning over captured task state."""

    def analyze(self, tasks: list[LocalTask], notes: list[NoteEntry] | None = None) -> TaskAnalysis:
        open_tasks = [task for task in tasks if task.status == "open"]
        duplicate_groups = _find_duplicate_groups(open_tasks)
        vague_tasks = [task.text for task in open_tasks if _is_vague(task.text)]
        time_related_tasks = [task.text for task in open_tasks if _has_time_reference(task.text)]
        suggested_focus = self.suggest_next_task(open_tasks, notes)
        possible_blocker = _possible_blocker(
            total_open_tasks=len(open_tasks),
            duplicate_groups=duplicate_groups,
            vague_tasks=vague_tasks,
        )
        suggested_plan = _suggested_plan(
            focus=suggested_focus,
            has_duplicates=bool(duplicate_groups),
            has_tasks=bool(open_tasks),
        )
        return TaskAnalysis(
            total_open_tasks=len(open_tasks),
            duplicate_groups=duplicate_groups,
            vague_tasks=vague_tasks,
            time_related_tasks=time_related_tasks,
            suggested_focus=suggested_focus,
            possible_blocker=possible_blocker,
            suggested_plan=suggested_plan,
            generated_by="local-task-reasoner",
        )

    def suggest_next_task(self, tasks: list[LocalTask], notes: list[NoteEntry] | None = None) -> str:
        _ = notes
        open_tasks = [task for task in tasks if task.status == "open"]
        if not open_tasks:
            return "No open tasks. Add one clear task."

        duplicate_texts = set(_duplicate_member_texts(_find_duplicate_groups(open_tasks)))
        for task in open_tasks:
            if task.text in duplicate_texts:
                continue
            if _has_time_reference(task.text):
                return task.text
        for task in open_tasks:
            if task.text in duplicate_texts:
                continue
            if not _is_vague(task.text):
                return task.text
        return open_tasks[0].text

    def cleanup_preview(self, tasks: list[LocalTask]) -> list[DuplicateCleanupGroup]:
        open_tasks = [task for task in tasks if task.status == "open"]
        return _build_cleanup_groups(open_tasks)


def get_task_reasoning_task_limit() -> int:
    return _get_positive_int_env("LEO_TASK_REASONING_TASK_LIMIT", default=50)


def get_task_reasoning_note_limit() -> int:
    return _get_positive_int_env("LEO_TASK_REASONING_NOTE_LIMIT", default=20)


def describe_suggestion_reason(analysis: TaskAnalysis) -> str:
    if analysis.suggested_focus == "No open tasks. Add one clear task.":
        return "There are no open tasks yet."
    if analysis.suggested_focus in analysis.time_related_tasks:
        return "It has a time reference and is specific."
    if analysis.suggested_focus not in analysis.vague_tasks:
        return "It is specific enough to act on next."
    return "It is the next available open task."


def _find_duplicate_groups(tasks: list[LocalTask]) -> list[list[str]]:
    grouped: dict[str, list[str]] = {}
    for task in tasks:
        normalized = _normalize_task_text(task.text)
        grouped.setdefault(normalized, []).append(task.text)
    return [texts for texts in grouped.values() if len(texts) > 1]


def _build_cleanup_groups(tasks: list[LocalTask]) -> list[DuplicateCleanupGroup]:
    grouped: dict[str, list[LocalTask]] = {}
    for task in tasks:
        normalized = _normalize_task_text(task.text)
        grouped.setdefault(normalized, []).append(task)

    proposals: list[DuplicateCleanupGroup] = []
    for group in grouped.values():
        if len(group) <= 1:
            continue
        ordered = sorted(group, key=lambda task: task.created_at)
        keep = ordered[0]
        remove = ordered[1:]
        proposals.append(
            DuplicateCleanupGroup(
                keep_task_id=keep.id,
                keep_text=keep.text,
                remove_task_ids=[task.id for task in remove],
                remove_texts=[task.text for task in remove],
            )
        )
    return proposals


def _normalize_task_text(text: str) -> str:
    lowered = text.strip().lower()
    translation = str.maketrans("", "", string.punctuation)
    no_punctuation = lowered.translate(translation)
    return " ".join(no_punctuation.split())


def _is_vague(text: str) -> bool:
    normalized = _normalize_task_text(text)
    words = [word for word in normalized.split() if word]
    meaningful_words = [word for word in words if word not in {"the", "a", "an", "my", "to", "for", "and"}]
    if len(meaningful_words) < 3:
        return True
    return set(meaningful_words).issubset(_BROAD_WORDS)


def _has_time_reference(text: str) -> bool:
    normalized = text.lower()
    return any(pattern.search(normalized) for pattern in _TIME_PATTERNS)


def _possible_blocker(*, total_open_tasks: int, duplicate_groups: list[list[str]], vague_tasks: list[str]) -> str:
    if duplicate_groups:
        return "Duplicate tasks may confuse your focus."
    if total_open_tasks > 5:
        return "Too many open tasks may reduce focus."
    if vague_tasks:
        return "Some tasks are too vague to act on."
    if total_open_tasks == 0:
        return "No clear task captured."
    return "No obvious blocker."


def _suggested_plan(*, focus: str, has_duplicates: bool, has_tasks: bool) -> list[str]:
    if not has_tasks:
        return ["Add one task with /task add <your task>"]

    plan: list[str] = []
    if has_duplicates:
        plan.append("Review duplicates with /tasks cleanup-preview.")
    plan.append("Clarify the task if needed.")
    plan.append(f"Work on: {focus}")
    plan.append("Mark it done with /task done <number> when finished.")
    return plan


def _duplicate_member_texts(groups: list[list[str]]) -> list[str]:
    return [text for group in groups for text in group]


def _get_positive_int_env(name: str, *, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default
