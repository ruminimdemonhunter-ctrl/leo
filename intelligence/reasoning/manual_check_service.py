from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from intelligence.reasoning.smart_suggestion_engine import SmartSuggestion, SmartSuggestionEngine

if TYPE_CHECKING:
    from memory.core.memory_manager import MemoryManager
    from perception.files.project_inspector import ProjectInspector


@dataclass(frozen=True, slots=True)
class ManualCheckResult:
    check_id: str
    check_type: str
    summary: str
    findings: tuple[str, ...]
    suggested_commands: tuple[str, ...]
    created_at: datetime


class ManualCheckService:
    """Builds deterministic, read-only check summaries from local state."""

    def __init__(
        self,
        *,
        memory_manager: "MemoryManager",
        suggestion_engine: SmartSuggestionEngine,
    ) -> None:
        self._memory_manager = memory_manager
        self._suggestion_engine = suggestion_engine

    def run_check(self, check_type: str, *, project_inspector: "ProjectInspector") -> ManualCheckResult:
        normalized = check_type.strip().lower()
        if normalized == "project":
            return self._project_check(project_inspector=project_inspector)
        if normalized == "memory":
            return self._memory_check()
        if normalized == "workflows":
            return self._workflow_check()
        if normalized == "sessions":
            return self._session_check()
        if normalized == "suggestions":
            return self._suggestions_check(project_inspector=project_inspector)
        if normalized == "all":
            return self._all_check(project_inspector=project_inspector)
        raise ValueError("Unsupported check type.")

    def _project_check(self, *, project_inspector: "ProjectInspector") -> ManualCheckResult:
        now = datetime.now(UTC)
        current_project = self._memory_manager.get_current_project_workspace()
        if current_project is None:
            return ManualCheckResult(
                check_id=str(uuid4()),
                check_type="project",
                summary="No current project selected.",
                findings=("No current project is selected.",),
                suggested_commands=("/project list",),
                created_at=now,
            )
        findings = [f"Current project: {current_project.name}"]
        suggested_commands = ["/project brief", "/workspace plan"]
        try:
            brief = project_inspector.brief(current_project)
            findings.append(f"Project type: {brief.likely_project_type}")
            findings.append(f"Visible items: {brief.visible_items}")
        except Exception:
            findings.append("Project brief unavailable.")
        try:
            recent = project_inspector.recent_activity(current_project, limit=5)
            if recent.items:
                findings.append(f"Recent activity items: {len(recent.items)}")
                suggested_commands.append("/project recent")
        except Exception:
            findings.append("Recent activity unavailable.")
        return ManualCheckResult(
            check_id=str(uuid4()),
            check_type="project",
            summary=f"Project check for {current_project.name}.",
            findings=tuple(findings),
            suggested_commands=tuple(_dedupe_commands(suggested_commands)),
            created_at=now,
        )

    def _memory_check(self) -> ManualCheckResult:
        now = datetime.now(UTC)
        projects = self._memory_manager.list_project_workspaces()
        project_memory_count = sum(len(self._memory_manager.list_project_memories(project.id)) for project in projects)
        conversation_stats = self._memory_manager.get_conversation_stats()
        findings = (
            f"Conversation turns: {int(conversation_stats.get('total_turns', 0) or 0)}",
            f"Preferences: {len(self._memory_manager.list_preferences())}",
            f"Project workspaces: {len(projects)}",
            f"Project memories: {project_memory_count}",
            f"Workflows: {len(self._memory_manager.list_workflows())}",
            f"Workflow patterns: {len(self._memory_manager.list_workflow_patterns())}",
            f"Session profiles: {len(self._memory_manager.list_session_profiles())}",
            f"Tasks: {len(self._memory_manager.list_local_tasks(limit=500))}",
            f"Notes: {len(self._memory_manager.list_notes(limit=500))}",
        )
        return ManualCheckResult(
            check_id=str(uuid4()),
            check_type="memory",
            summary="Memory overview generated.",
            findings=findings,
            suggested_commands=("/memory overview",),
            created_at=now,
        )

    def _workflow_check(self) -> ManualCheckResult:
        now = datetime.now(UTC)
        workflows = self._memory_manager.list_workflows()
        patterns = self._memory_manager.list_workflow_patterns()
        findings = [
            f"Saved workflows: {len(workflows)}",
            f"Workflow patterns: {len(patterns)}",
        ]
        commands = ["/workflow list"]
        if patterns:
            top_pattern = max(patterns, key=lambda pattern: (pattern.usage_count, pattern.success_count, pattern.updated_at))
            findings.append(f"Most-used workflow: {top_pattern.workflow_name} ({top_pattern.usage_count} uses)")
            commands.append(f"/workflow preview {top_pattern.workflow_id}")
        return ManualCheckResult(
            check_id=str(uuid4()),
            check_type="workflows",
            summary="Workflow check completed.",
            findings=tuple(findings),
            suggested_commands=tuple(_dedupe_commands(commands)),
            created_at=now,
        )

    def _session_check(self) -> ManualCheckResult:
        now = datetime.now(UTC)
        profiles = self._memory_manager.list_session_profiles()
        findings = [f"Saved session profiles: {len(profiles)}"]
        commands = ["/session profiles" if profiles else "/session suggestions"]
        if profiles:
            findings.append("Saved session profiles are available for review.")
        else:
            findings.append("No saved session profiles are available.")
        return ManualCheckResult(
            check_id=str(uuid4()),
            check_type="sessions",
            summary="Session check completed.",
            findings=tuple(findings),
            suggested_commands=tuple(_dedupe_commands(commands)),
            created_at=now,
        )

    def _suggestions_check(self, *, project_inspector: "ProjectInspector") -> ManualCheckResult:
        now = datetime.now(UTC)
        suggestions = self._suggestion_engine.generate(project_inspector=project_inspector)
        findings = tuple(f"{suggestion.title} ({suggestion.confidence})" for suggestion in suggestions)
        commands = tuple(
            _dedupe_commands(
                [suggestion.recommended_command for suggestion in suggestions if suggestion.recommended_command]
            )
        )
        return ManualCheckResult(
            check_id=str(uuid4()),
            check_type="suggestions",
            summary=f"Generated {len(suggestions)} suggestion(s).",
            findings=findings or ("No suggestions available right now.",),
            suggested_commands=commands,
            created_at=now,
        )

    def _all_check(self, *, project_inspector: "ProjectInspector") -> ManualCheckResult:
        now = datetime.now(UTC)
        checks = (
            self._project_check(project_inspector=project_inspector),
            self._memory_check(),
            self._workflow_check(),
            self._session_check(),
            self._suggestions_check(project_inspector=project_inspector),
        )
        findings: list[str] = []
        commands: list[str] = []
        for check in checks:
            findings.append(f"[{check.check_type}] {check.summary}")
            findings.extend(check.findings)
            commands.extend(check.suggested_commands)
        return ManualCheckResult(
            check_id=str(uuid4()),
            check_type="all",
            summary="Combined manual checks completed.",
            findings=tuple(findings),
            suggested_commands=tuple(_dedupe_commands(commands)),
            created_at=now,
        )


def _dedupe_commands(commands: list[str] | tuple[str, ...]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for command in commands:
        normalized = command.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(normalized)
    return deduped
