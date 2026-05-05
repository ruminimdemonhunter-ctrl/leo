from __future__ import annotations

from dataclasses import dataclass
import os

from memory.core import ConversationTurn, LocalTask, MemoryManager, NoteEntry


@dataclass(frozen=True, slots=True)
class DailyBrief:
    open_tasks: list[LocalTask]
    recent_notes: list[NoteEntry]
    recent_conversation_turns: list[ConversationTurn]
    suggested_focus: str
    possible_blocker: str
    next_action: str
    generated_by: str


class DailyBriefService:
    """Builds a deterministic local daily brief from captured memory."""

    def __init__(self, *, memory_manager: MemoryManager) -> None:
        self._memory_manager = memory_manager

    def generate(self, session_id: str | None = None) -> DailyBrief:
        task_limit = get_daily_brief_task_limit()
        note_limit = get_daily_brief_note_limit()
        conversation_limit = get_daily_brief_conversation_limit()

        all_tasks = self._memory_manager.list_local_tasks(limit=max(task_limit * 4, 20))
        open_tasks = [task for task in all_tasks if task.status == "open"][:task_limit]
        recent_notes = self._memory_manager.list_notes(limit=note_limit)
        conversation_turns = (
            self._memory_manager.get_turns_by_session(session_id, limit=conversation_limit)
            if session_id
            else self._memory_manager.get_recent_turns(limit=conversation_limit)
        )

        suggested_focus = _suggested_focus(open_tasks, recent_notes)
        possible_blocker = _possible_blocker(
            open_task_count=self._memory_manager.count_open_local_tasks(),
            conversation_turns=conversation_turns,
        )
        next_action = _next_action(open_tasks, recent_notes)

        return DailyBrief(
            open_tasks=open_tasks,
            recent_notes=recent_notes,
            recent_conversation_turns=conversation_turns,
            suggested_focus=suggested_focus,
            possible_blocker=possible_blocker,
            next_action=next_action,
            generated_by="local-daily-brief",
        )


def get_daily_brief_task_limit() -> int:
    return _get_positive_int_env("LEO_BRIEF_TASK_LIMIT", default=5)


def get_daily_brief_note_limit() -> int:
    return _get_positive_int_env("LEO_BRIEF_NOTE_LIMIT", default=5)


def get_daily_brief_conversation_limit() -> int:
    return _get_positive_int_env("LEO_BRIEF_CONVERSATION_LIMIT", default=5)


def summarize_recent_conversation_themes(turns: list[ConversationTurn]) -> str:
    successful_prompts: list[str] = []
    for turn in reversed(turns):
        if turn.success and turn.assistant_response and turn.assistant_response.strip():
            text = turn.user_message.strip()
            if text:
                successful_prompts.append(text)
        if len(successful_prompts) == 2:
            break

    if not successful_prompts:
        return "No recent conversation context."
    if len(successful_prompts) == 1:
        return f"You recently discussed {successful_prompts[0]}."
    return f"You recently discussed {successful_prompts[0]} and {successful_prompts[1]}."


def _suggested_focus(open_tasks: list[LocalTask], notes: list[NoteEntry]) -> str:
    if open_tasks:
        return open_tasks[0].text
    if notes:
        return f"Review this note: {notes[0].text}"
    return "Create one clear task."


def _possible_blocker(*, open_task_count: int, conversation_turns: list[ConversationTurn]) -> str:
    if open_task_count > 5:
        return "You have many open tasks. Pick one and finish it first."
    if open_task_count == 0:
        return "No clear task captured."
    if any(not turn.success for turn in conversation_turns):
        return "Provider or connectivity issues may exist."
    return "No obvious blocker."


def _next_action(open_tasks: list[LocalTask], notes: list[NoteEntry]) -> str:
    if open_tasks:
        return f"Start with: {open_tasks[0].text}"
    if notes:
        return "Turn one note into a task."
    return "Add one task with /task add <your task>"


def _get_positive_int_env(name: str, *, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default
