from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import shutil
from uuid import uuid4

from core.shared.assistant_identity import AssistantIdentity
from core.events import Event
from core.orchestrator import Orchestrator
from execution.adapters.application_launcher import ApplicationLauncher
from execution.adapters.file_operation_executor import FileOperationExecutor, FileOperationResult
from execution.adapters.manual_workflow_executor import ManualWorkflowExecutor, PendingWorkflowPreview, WorkflowExecutionResult
from core.shared.enums import EventType
from execution.core.execution_result import ExecutionResult
from execution.safety import (
    AppAllowlist,
    AppResolution,
    FileOperationPreview,
    FileOperationPreviewer,
    PendingExecutionProposal,
    PendingFileMove,
    PendingFileOperation,
)
from interface.response_formatter import ResponseFormatter
from intelligence.planning.action_planner import ActionPlan, ActionPlanner
from intelligence.planning.file_organization_planner import FileOrganizationPlan, FileOrganizationPlanner
from intelligence.planning.workflow_preview_planner import WorkflowPreview, WorkflowPreviewPlanner, WorkflowPreviewStep
from intelligence.planning.workspace_preparation_planner import WorkspacePreparationPlan, WorkspacePreparationPlanner
from intelligence.reasoning.daily_brief import DailyBrief, summarize_recent_conversation_themes
from intelligence.reasoning.assistant_plan_service import AssistantPlan
from intelligence.reasoning.assistant_behavior_router import AssistantBehaviorRoute, AssistantBehaviorRouter
from intelligence.reasoning.browser_task_planner import BrowserTaskPlan
from intelligence.reasoning.capability_planner import CapabilityPlan
from intelligence.reasoning.manual_check_service import ManualCheckResult
from intelligence.reasoning.prompt_failure_analysis_service import PromptFailureAnalysis
from intelligence.reasoning.recovery_explanation_service import RecoveryExplanation, RecoveryExplanationService
from intelligence.reasoning.sensitive_action_policy import SensitiveActionPolicyResult
from intelligence.reasoning.system_maintenance_planner import SystemMaintenancePlan
from intelligence.reasoning.task_reasoner import DuplicateCleanupGroup, TaskAnalysis, describe_suggestion_reason
from intelligence.reasoning.web_research_planner import WebResearchPlan
from memory.core import (
    ContactMemoryRecord,
    ConversationTurn,
    ExecutionAuditEvent,
    LocalTask,
    NoteEntry,
    PreferenceRecord,
    PromptEvaluationRecord,
    ProjectMemoryRecord,
    ProjectWorkspace,
    RoutineRecord,
    SessionProfileRecord,
    SessionProfileSuggestion,
    WorkflowPatternRecord,
    WorkflowRecord,
    WorkflowTemplate,
)
from memory.core.conversation_memory import serialize_utc_timestamp
from perception.files.file_inspector import FileInspection, FileInspector, FileItem, SafeLocationResolver
from perception.files.project_inspector import ProjectBrief, ProjectInspector, RecentProjectActivitySummary
from perception.system_monitor.system_inspector import ProcessInfo, SystemContext, SystemInspector, SystemResources, SystemStatus
from intelligence.reasoning.smart_suggestion_engine import SmartSuggestion


@dataclass(frozen=True, slots=True)
class PendingTaskCleanup:
    created_at: datetime
    duplicate_groups: tuple[DuplicateCleanupGroup, ...]
    remove_task_ids: tuple[str, ...]
    keep_task_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PendingMemoryDeletion:
    created_at: datetime
    memory_type: str
    item_id: str
    label: str


_SAFE_OPEN_PATTERN = re.compile(r"^[a-z0-9 _-]+$")
_BANNED_OPEN_INPUTS = {"cmd", "powershell", "bash"}
_KNOWN_WINDOWS_BUILTINS = {"notepad", "calc"}


class CLIApp:
    """Minimal local text interface for the first LEO vertical slice."""

    def __init__(
        self,
        orchestrator: Orchestrator | None = None,
        formatter: ResponseFormatter | None = None,
        *,
        session_id: str | None = None,
    ) -> None:
        self._orchestrator = orchestrator or Orchestrator()
        self._formatter = formatter or ResponseFormatter()
        self._session_id = session_id or str(uuid4())
        self._pending_task_cleanup: PendingTaskCleanup | None = None
        self._pending_execution_proposal: PendingExecutionProposal | None = None
        self._pending_file_operation: PendingFileOperation | None = None
        self._pending_workflow_preview: PendingWorkflowPreview | None = None
        self._pending_memory_deletion: PendingMemoryDeletion | None = None
        self._system_inspector = SystemInspector()
        self._file_location_resolver = SafeLocationResolver()
        self._file_inspector = FileInspector(resolver=self._file_location_resolver)
        self._project_inspector = ProjectInspector(project_root=Path.cwd())
        self._file_organization_planner = FileOrganizationPlanner()
        self._workspace_preparation_planner = WorkspacePreparationPlanner()
        self._app_allowlist = AppAllowlist.load()
        self._application_launcher = ApplicationLauncher()
        self._workflow_preview_planner = WorkflowPreviewPlanner(app_allowlist=self._app_allowlist)
        self._file_operation_previewer = FileOperationPreviewer()
        self._file_operation_executor = FileOperationExecutor()
        self._manual_workflow_executor = ManualWorkflowExecutor(
            project_inspector=self._project_inspector,
            workspace_preparation_planner=self._workspace_preparation_planner,
            app_allowlist=self._app_allowlist,
            application_launcher=self._application_launcher,
        )
        self._behavior_router = AssistantBehaviorRouter()
        self._recovery_explainer = RecoveryExplanationService()
        self._action_planner = ActionPlanner()
        self._last_workspace_plan: WorkspacePreparationPlan | None = None

    def run(self) -> int:
        print("LEO started. Type 'exit' to quit.")
        try:
            while True:
                raw_input_text = input("You: ").strip()
                if raw_input_text.lower() in {"exit", "quit", "q"}:
                    break
                if not raw_input_text:
                    continue
                if raw_input_text.startswith("/history"):
                    self._print_history(raw_input_text)
                    continue
                if raw_input_text.startswith("/contact"):
                    self._handle_contact_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/maintenance"):
                    self._handle_maintenance_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/policy"):
                    self._handle_policy_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/browser"):
                    self._handle_browser_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/research"):
                    self._handle_research_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/capability"):
                    self._handle_capability_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/eval"):
                    self._handle_eval_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/router explain"):
                    self._handle_router_explain(raw_input_text)
                    continue
                if raw_input_text.startswith("/assistant"):
                    self._handle_assistant_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/recover"):
                    self._handle_recover_command(raw_input_text)
                    continue
                if raw_input_text.strip().lower() == "/identity":
                    print(_format_identity(self._orchestrator.get_assistant_identity()))
                    continue
                if raw_input_text.strip().lower() == "/status":
                    print(_format_runtime_status(self._orchestrator.get_runtime_status(self._session_id)))
                    continue
                if raw_input_text.strip().lower() == "/brief":
                    print(_format_daily_brief(self._orchestrator.get_daily_brief(self._session_id)))
                    continue
                if raw_input_text.strip().lower() == "/suggest":
                    self._handle_suggest_command()
                    continue
                if raw_input_text.startswith("/check"):
                    self._handle_check_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/open"):
                    self._handle_open_command(raw_input_text)
                    continue
                if raw_input_text.strip().lower() == "/confirm":
                    print(self._confirm_pending_execution())
                    continue
                if raw_input_text.strip().lower() == "/cancel":
                    print(self._cancel_pending_execution())
                    continue
                if raw_input_text.startswith("/execution"):
                    self._handle_execution_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/plan"):
                    self._handle_plan_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/files"):
                    self._handle_files_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/project"):
                    self._handle_project_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/workflow"):
                    self._handle_workflow_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/session"):
                    self._handle_session_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/routine"):
                    self._handle_routine_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/workspace"):
                    self._handle_workspace_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/system"):
                    self._handle_system_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/memory"):
                    self._handle_memory_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/tasks"):
                    self._handle_tasks_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/task"):
                    self._handle_task_command(raw_input_text)
                    continue
                if raw_input_text.startswith("/note"):
                    self._handle_note_command(raw_input_text)
                    continue

                route = self._behavior_router.route(raw_input_text)
                if route.route_type != "conversation" and route.command and route.confidence in {"moderate", "high"}:
                    self._dispatch_local_command(route.command)
                    continue

                before = len(self._orchestrator.get_execution_results())
                self._orchestrator.receive_event(
                    Event.create(
                        source="interface.cli",
                        event_type=EventType.USER_REQUEST_RECEIVED.value,
                        payload={
                            "request": raw_input_text,
                            "session_id": self._session_id,
                            "interface_source": "interface.cli",
                        },
                    )
                )
                result = self._latest_result(before)
                if result is None:
                    print(f"LEO: {self._with_recovery('LEO could not complete that request.', operation_type='empty_response', original_request=raw_input_text)}")
                    continue

                print(f"LEO: {self._formatter.format(result)}")
        except KeyboardInterrupt:
            print("\nLEO stopped.")
        return 0

    def _latest_result(self, previous_count: int) -> ExecutionResult | None:
        results = self._orchestrator.get_execution_results()
        if len(results) <= previous_count:
            return None
        return results[-1]

    def _print_history(self, raw_input_text: str) -> None:
        history_scope = raw_input_text.strip().lower()
        if history_scope == "/history all":
            turns = self._orchestrator.get_recent_conversation_turns()
        else:
            turns = self._orchestrator.get_conversation_turns_by_session(self._session_id)

        if not turns:
            print("LEO: No conversation history available.")
            return

        print(_format_history(turns))

    def _handle_memory_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        normalized = command.lower()
        help_text = (
            "Unknown memory command. Try: /memory stats, /memory sessions, /memory clear-session, "
            "/memory overview, /memory review preferences, /memory review projects, "
            "/memory review project-memories, /memory review workflows, /memory review workflow-patterns, "
            "/memory review sessions, /memory set preference <category> <key> <value>, "
            "/memory get preference <category> <key>, /memory list preferences [category], "
            "/memory delete preference <preference_id>, /memory delete-preview <type> <id>, "
            "/memory delete-confirm, or /memory delete-cancel"
        )

        try:
            if normalized == "/memory overview":
                overview = self._build_memory_overview()
                self._record_memory_governance_audit_event(
                    "memory_overview_viewed",
                    scope="overview",
                    target=None,
                    success=True,
                )
                print(_format_memory_overview(overview))
                return

            if normalized.startswith("/memory review "):
                review_type = command.split(maxsplit=2)[2].strip().lower() if len(command.split(maxsplit=2)) == 3 else ""
                review_output = self._handle_memory_review(review_type)
                if review_output is None:
                    print("Unsupported memory review type.")
                    return
                print(review_output)
                return

            if normalized.startswith("/memory delete-preview "):
                parts = command.split(maxsplit=3)
                if len(parts) != 4:
                    print(help_text)
                    return
                memory_type = parts[2].strip().lower()
                item_id = parts[3].strip()
                pending = self._build_memory_delete_preview(memory_type, item_id)
                if pending is None:
                    self._pending_memory_deletion = None
                    self._record_memory_governance_audit_event(
                        "memory_delete_failed",
                        scope=memory_type,
                        target=item_id,
                        success=False,
                        error="Unsupported memory type or item not found.",
                    )
                    print("Unsupported memory type or item not found.")
                    return
                self._pending_memory_deletion = pending
                self._record_memory_governance_audit_event(
                    "memory_delete_preview_created",
                    scope=pending.memory_type,
                    target=pending.item_id,
                    success=True,
                )
                print(_format_memory_delete_preview(pending))
                return

            if normalized == "/memory delete-confirm":
                print(self._confirm_memory_delete())
                return

            if normalized == "/memory delete-cancel":
                print(self._cancel_memory_delete())
                return

            if normalized.startswith("/memory set preference "):
                parts = command.split(maxsplit=5)
                if len(parts) < 6:
                    print(help_text)
                    return
                category = parts[3]
                key = parts[4]
                value = _parse_preference_cli_value(parts[5])
                preference = self._orchestrator.set_preference(category, key, value)
                self._record_preference_audit_event("preference_set", preference=preference, success=True)
                print(_format_preference_saved(preference))
                return

            if normalized.startswith("/memory get preference "):
                parts = command.split(maxsplit=4)
                if len(parts) != 5:
                    print(help_text)
                    return
                category = parts[3]
                key = parts[4]
                preference = self._orchestrator.get_preference(category, key)
                if preference is None:
                    self._record_preference_audit_event(
                        "preference_viewed",
                        preference=None,
                        success=False,
                        category=category,
                        key=key,
                        error="Preference not found.",
                    )
                    print("Preference not found.")
                    return
                self._record_preference_audit_event("preference_viewed", preference=preference, success=True)
                print(_format_preference_detail(preference))
                return

            if normalized.startswith("/memory list preferences"):
                parts = command.split(maxsplit=3)
                category = parts[3] if len(parts) == 4 else None
                preferences = self._orchestrator.list_preferences(category)
                for preference in preferences:
                    self._record_preference_audit_event("preference_viewed", preference=preference, success=True)
                print(_format_preference_list(preferences, category=category))
                return

            if normalized.startswith("/memory delete preference "):
                parts = command.split(maxsplit=3)
                if len(parts) != 4:
                    print(help_text)
                    return
                preference_id = parts[3].strip()
                preference = next(
                    (item for item in self._orchestrator.list_preferences() if item.preference_id == preference_id),
                    None,
                )
                deleted = self._orchestrator.delete_preference(preference_id)
                self._record_preference_audit_event(
                    "preference_deleted",
                    preference=preference,
                    success=deleted,
                    error=None if deleted else "Preference not found.",
                )
                print("Preference deleted." if deleted else "Preference not found.")
                return

            if normalized == "/memory stats":
                stats = self._orchestrator.get_conversation_stats(current_session_id=self._session_id)
                print(_format_memory_stats(stats))
                return

            if normalized.startswith("/memory sessions"):
                parts = command.split()
                limit = _parse_sessions_limit(parts[2] if len(parts) > 2 else None)
                sessions = self._orchestrator.list_conversation_sessions(limit=limit)
                print(_format_memory_sessions(sessions))
                return

            if normalized == "/memory clear-session":
                deleted = self._orchestrator.clear_conversation_session(self._session_id)
                self._clear_pending_task_cleanup()
                if deleted <= 0:
                    print("No turns found for current session.")
                    return
                print(f"Cleared {deleted} turns from current session.")
                return
        except Exception:
            print("Memory is unavailable right now.")
            return

        print(help_text)

    def _handle_task_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        normalized = command.lower()

        try:
            if normalized.startswith("/task add "):
                text = command[len("/task add ") :].strip()
                if not text:
                    print("Unknown task command. Try: /task add <text>, /task list, or /task done <task_id_or_number>")
                    return
                task = self._orchestrator.add_local_task(text, session_id=self._session_id)
                self._clear_pending_task_cleanup()
                print(f"Task added: 1. {task.text}")
                return

            if normalized.startswith("/task list"):
                parts = command.split()
                limit = _parse_list_limit(parts[2] if len(parts) > 2 else None)
                tasks = self._orchestrator.list_local_tasks(limit=limit)
                print(_format_tasks(tasks))
                return

            if normalized.startswith("/task done "):
                identifier = command[len("/task done ") :].strip()
                task = self._orchestrator.complete_local_task(identifier, visible_limit=20)
                if task is None:
                    print("Task not found.")
                    return
                self._clear_pending_task_cleanup()
                print(f"Task completed: {task.text}")
                return
        except Exception:
            print("Memory is unavailable right now.")
            return

        print("Unknown task command. Try: /task add <text>, /task list, or /task done <task_id_or_number>")

    def _handle_tasks_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip().lower()

        try:
            if command == "/tasks analyze":
                print(_format_task_analysis(self._orchestrator.analyze_tasks()))
                return
            if command == "/tasks suggest":
                analysis = self._orchestrator.analyze_tasks()
                print(_format_task_suggestion(analysis))
                return
            if command == "/tasks cleanup-preview":
                groups = self._orchestrator.preview_task_cleanup()
                if not groups:
                    self._clear_pending_task_cleanup()
                    print("No duplicate tasks found.")
                    return
                self._pending_task_cleanup = PendingTaskCleanup(
                    created_at=datetime.now(UTC),
                    duplicate_groups=groups,
                    remove_task_ids=tuple(task_id for group in groups for task_id in group.remove_task_ids),
                    keep_task_ids=tuple(group.keep_task_id for group in groups),
                )
                print(_format_cleanup_preview(groups))
                return
            if command == "/tasks cleanup-confirm":
                print(self._confirm_task_cleanup())
                return
        except Exception:
            print("Memory is unavailable right now.")
            return

        print("Unknown tasks command. Try: /tasks analyze, /tasks suggest, /tasks cleanup-preview, or /tasks cleanup-confirm")

    def _handle_note_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        normalized = command.lower()

        try:
            if normalized.startswith("/note add "):
                text = command[len("/note add ") :].strip()
                if not text:
                    print("Unknown note command. Try: /note add <text> or /note list")
                    return
                note = self._orchestrator.add_note(text, session_id=self._session_id)
                print(f"Note added: {note.text}")
                return

            if normalized.startswith("/note list"):
                parts = command.split()
                limit = _parse_list_limit(parts[2] if len(parts) > 2 else None)
                notes = self._orchestrator.list_notes(limit=limit)
                print(_format_notes(notes))
                return
        except Exception:
            print("Memory is unavailable right now.")
            return

        print("Unknown note command. Try: /note add <text> or /note list")

    def _handle_router_explain(self, raw_input_text: str) -> None:
        text = raw_input_text[len("/router explain") :].strip()
        if not text:
            print("Usage: /router explain <text>")
            return
        route = self._behavior_router.route(text)
        print(_format_router_explain(text, route))

    def _handle_contact_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        normalized = command.lower()
        help_text = "Unknown contact command. Try: /contact add, /contact list, /contact show <contact_id>, /contact find <query>, or /contact delete <contact_id>"

        try:
            if normalized == "/contact add":
                display_name = input("Display name: ").strip()
                aliases_raw = input("Aliases (comma-separated, optional): ").strip()
                preferred_channel = input("Preferred channel (optional): ").strip()
                channel_hint = input("Channel hint (optional): ").strip()
                notes = input("Notes (optional): ").strip()
                aliases = [item.strip() for item in aliases_raw.split(",") if item.strip()] if aliases_raw else None
                contact = self._orchestrator.add_contact(
                    display_name,
                    aliases=aliases,
                    preferred_channel=preferred_channel or None,
                    channel_hint=channel_hint or None,
                    notes=notes or None,
                )
                self._record_contact_audit_event("contact_added", contact=contact, success=True)
                print(_format_contact_saved(contact))
                return

            if normalized == "/contact list":
                contacts = self._orchestrator.list_contacts()
                for contact in contacts:
                    self._record_contact_audit_event("contact_viewed", contact=contact, success=True)
                print(_format_contact_list(contacts))
                return

            if normalized.startswith("/contact show "):
                parts = command.split(maxsplit=2)
                if len(parts) != 3:
                    print(help_text)
                    return
                contact = self._orchestrator.get_contact(parts[2].strip())
                if contact is None:
                    print("Contact not found.")
                    return
                self._record_contact_audit_event("contact_viewed", contact=contact, success=True)
                print(_format_contact_detail(contact))
                return

            if normalized.startswith("/contact find "):
                parts = command.split(maxsplit=2)
                if len(parts) != 3:
                    print(help_text)
                    return
                query = parts[2].strip()
                contacts = self._orchestrator.find_contact(query)
                for contact in contacts:
                    self._record_contact_audit_event("contact_found", contact=contact, success=True)
                print(_format_contact_find_results(query, contacts))
                return

            if normalized.startswith("/contact delete "):
                parts = command.split(maxsplit=2)
                if len(parts) != 3:
                    print(help_text)
                    return
                contact_id = parts[2].strip()
                contact = self._orchestrator.get_contact(contact_id)
                deleted = self._orchestrator.delete_contact(contact_id)
                if not deleted or contact is None:
                    print("Contact not found.")
                    return
                self._record_contact_audit_event("contact_deleted", contact=contact, success=True)
                print("Contact deleted.")
                return
        except ValueError as error:
            print(str(error))
            return
        except Exception:
            print("Contact memory is unavailable right now.")
            return

        print(help_text)

    def _handle_eval_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        normalized = command.lower()
        help_text = (
            "Unknown eval command. Try: /eval prompt <text>, /eval list [limit], "
            "/eval show <eval_id>, /eval mark <eval_id> <failure_type> [notes], /eval delete <eval_id>, "
            "/eval failures, /eval failures recent [limit], or /eval failures focus"
        )

        try:
            if normalized == "/eval failures":
                analysis = self._orchestrator.analyze_prompt_failures(limit=100, recent_limit=5)
                self._record_prompt_failure_analysis_audit_event(
                    event_type="prompt_failure_analysis_viewed",
                    analysis=analysis,
                    success=True,
                )
                print(_format_prompt_failure_analysis(analysis))
                return

            if normalized.startswith("/eval failures recent"):
                parts = command.split()
                limit = _parse_list_limit(parts[3] if len(parts) > 3 else None, default=5, maximum=50)
                analysis = self._orchestrator.analyze_prompt_failures(limit=100, recent_limit=limit)
                self._record_prompt_failure_analysis_audit_event(
                    event_type="prompt_failure_analysis_viewed",
                    analysis=analysis,
                    success=True,
                )
                print(_format_prompt_failure_recent(analysis, limit=limit))
                return

            if normalized == "/eval failures focus":
                analysis = self._orchestrator.analyze_prompt_failures(limit=100, recent_limit=5)
                self._record_prompt_failure_analysis_audit_event(
                    event_type="prompt_failure_focus_viewed",
                    analysis=analysis,
                    success=True,
                )
                print(_format_prompt_failure_focus(analysis))
                return

            if normalized.startswith("/eval prompt "):
                prompt = command[len("/eval prompt ") :].strip()
                if not prompt:
                    print("Usage: /eval prompt <text>")
                    return
                route = self._behavior_router.route(prompt)
                plan = self._orchestrator.create_assistant_plan(prompt, project_inspector=self._project_inspector)
                capability_plan = self._orchestrator.create_capability_plan(prompt)
                policy_result = self._orchestrator.check_sensitive_action_policy(prompt)
                maintenance_plan = (
                    self._orchestrator.create_system_maintenance_plan(prompt)
                    if any(item.capability_id in {"system_check", "cleanup_plan"} for item in capability_plan.capabilities)
                    else None
                )
                browser_plan = (
                    self._orchestrator.create_browser_task_plan(prompt)
                    if any(item.capability_id == "browser_task" for item in capability_plan.capabilities)
                    else None
                )
                research_plan = (
                    self._orchestrator.create_web_research_plan(prompt)
                    if any(item.capability_id == "web_research" for item in capability_plan.capabilities)
                    else None
                )
                provider_would_be_used = route.route_type == "conversation"
                response_preview = _build_prompt_evaluation_preview(
                    route=route,
                    plan=plan,
                    capability_plan=capability_plan,
                    policy_result=policy_result,
                    maintenance_plan=maintenance_plan,
                    browser_plan=browser_plan,
                    research_plan=research_plan,
                    provider_would_be_used=provider_would_be_used,
                )
                record = self._orchestrator.record_prompt_evaluation(
                    prompt=prompt,
                    router_route_type=route.route_type,
                    router_command=route.command,
                    router_confidence=route.confidence,
                    assistant_plan_id=plan.assistant_plan_id,
                    response_preview=response_preview,
                )
                self._record_prompt_evaluation_audit_event(
                    event_type="prompt_evaluation_created",
                    record=record,
                    success=True,
                )
                print(
                    _format_prompt_evaluation_result(
                        record,
                        plan=plan,
                        capability_plan=capability_plan,
                        policy_result=policy_result,
                        maintenance_plan=maintenance_plan,
                        browser_plan=browser_plan,
                        research_plan=research_plan,
                        provider_would_be_used=provider_would_be_used,
                    )
                )
                return

            if normalized.startswith("/eval list"):
                parts = command.split()
                limit = _parse_list_limit(parts[2] if len(parts) > 2 else None)
                records = self._orchestrator.list_prompt_evaluations(limit)
                for record in records:
                    self._record_prompt_evaluation_audit_event(
                        event_type="prompt_evaluation_viewed",
                        record=record,
                        success=True,
                    )
                print(_format_prompt_evaluation_list(records))
                return

            if normalized.startswith("/eval show "):
                parts = command.split(maxsplit=2)
                if len(parts) != 3:
                    print(help_text)
                    return
                record = self._orchestrator.get_prompt_evaluation(parts[2].strip())
                if record is None:
                    print("Evaluation not found.")
                    return
                self._record_prompt_evaluation_audit_event(
                    event_type="prompt_evaluation_viewed",
                    record=record,
                    success=True,
                )
                print(_format_prompt_evaluation_detail(record))
                return

            if normalized.startswith("/eval mark "):
                parts = command.split(maxsplit=4)
                if len(parts) < 4:
                    print(help_text)
                    return
                eval_id = parts[2].strip()
                failure_type = parts[3].strip()
                notes = parts[4].strip() if len(parts) == 5 else None
                updated = self._orchestrator.update_prompt_evaluation(
                    eval_id,
                    failure_type=failure_type,
                    notes=notes,
                )
                if updated is None:
                    print("Evaluation not found.")
                    return
                self._record_prompt_evaluation_audit_event(
                    event_type="prompt_evaluation_marked",
                    record=updated,
                    success=True,
                )
                print(_format_prompt_evaluation_marked(updated))
                return

            if normalized.startswith("/eval delete "):
                parts = command.split(maxsplit=2)
                if len(parts) != 3:
                    print(help_text)
                    return
                eval_id = parts[2].strip()
                record = self._orchestrator.get_prompt_evaluation(eval_id)
                deleted = self._orchestrator.delete_prompt_evaluation(eval_id)
                if not deleted or record is None:
                    print("Evaluation not found.")
                    return
                self._record_prompt_evaluation_audit_event(
                    event_type="prompt_evaluation_deleted",
                    record=record,
                    success=True,
                )
                print("Evaluation deleted.")
                return
        except ValueError as error:
            print(str(error))
            return
        except Exception:
            print("Evaluation is unavailable right now.")
            return

        print(help_text)

    def _handle_maintenance_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        if not command.lower().startswith("/maintenance plan "):
            print("Unknown maintenance command. Try: /maintenance plan <request>")
            return
        request = command[len("/maintenance plan ") :].strip()
        if not request:
            print("Usage: /maintenance plan <request>")
            return
        try:
            plan = self._orchestrator.create_system_maintenance_plan(request)
            self._record_maintenance_plan_audit_event(plan=plan, success=True)
            print(_format_system_maintenance_plan(plan))
        except Exception:
            print("Maintenance planning failed safely.")

    def _handle_policy_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        if not command.lower().startswith("/policy check "):
            print("Unknown policy command. Try: /policy check <request>")
            return
        request = command[len("/policy check ") :].strip()
        if not request:
            print("Usage: /policy check <request>")
            return
        try:
            result = self._orchestrator.check_sensitive_action_policy(request)
            self._record_sensitive_policy_audit_event(result=result, success=True)
            print(_format_sensitive_policy_result(result))
        except Exception:
            print("Sensitive action policy check failed safely.")

    def _handle_browser_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        if not command.lower().startswith("/browser plan "):
            print("Unknown browser command. Try: /browser plan <request>")
            return
        request = command[len("/browser plan ") :].strip()
        if not request:
            print("Usage: /browser plan <request>")
            return
        try:
            plan = self._orchestrator.create_browser_task_plan(request)
            self._record_browser_task_plan_audit_event(plan=plan, success=True)
            print(_format_browser_task_plan(plan))
        except Exception:
            print("Browser task planning failed safely.")

    def _handle_research_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        if not command.lower().startswith("/research plan "):
            print("Unknown research command. Try: /research plan <request>")
            return
        request = command[len("/research plan ") :].strip()
        if not request:
            print("Usage: /research plan <request>")
            return
        try:
            plan = self._orchestrator.create_web_research_plan(request)
            self._record_web_research_plan_audit_event(plan=plan, success=True)
            print(_format_web_research_plan(plan))
        except Exception:
            print("Research planning failed safely.")

    def _handle_capability_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        if not command.lower().startswith("/capability plan "):
            print("Unknown capability command. Try: /capability plan <request>")
            return
        request = command[len("/capability plan ") :].strip()
        if not request:
            print("Usage: /capability plan <request>")
            return
        try:
            plan = self._orchestrator.create_capability_plan(request)
            self._record_capability_plan_audit_event(plan=plan, success=True)
            print(_format_capability_plan(plan))
        except Exception:
            print("Capability planning failed safely.")

    def _handle_assistant_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        if not command.lower().startswith("/assistant plan "):
            print("Unknown assistant command. Try: /assistant plan <request>")
            return
        request = command[len("/assistant plan ") :].strip()
        if not request:
            print("Usage: /assistant plan <request>")
            return
        try:
            plan = self._orchestrator.create_assistant_plan(request, project_inspector=self._project_inspector)
            self._record_assistant_plan_audit_event(plan=plan, success=True)
            print(_format_assistant_plan(plan))
        except Exception:
            print("Assistant planning failed safely.")

    def _handle_recover_command(self, raw_input_text: str) -> None:
        failure_text = raw_input_text[len("/recover") :].strip()
        if not failure_text:
            print("Usage: /recover <failure text>")
            return
        operation_type, context = self._infer_recovery_context(failure_text)
        explanation = self._recovery_explainer.explain(
            operation_type=operation_type,
            original_request=None,
            failure_message=failure_text,
            context=context,
        )
        self._record_recovery_explanation_audit_event(operation_type=operation_type, success=True)
        print(_format_recovery_explanation(explanation))

    def _dispatch_local_command(self, command: str) -> None:
        if command.startswith("/check"):
            self._handle_check_command(command)
            return
        if command.startswith("/memory"):
            self._handle_memory_command(command)
            return
        if command.startswith("/workflow"):
            self._handle_workflow_command(command)
            return
        if command.startswith("/project"):
            self._handle_project_command(command)
            return
        if command.startswith("/session"):
            self._handle_session_command(command)
            return
        if command.startswith("/suggest"):
            self._handle_suggest_command()
            return
        if command.startswith("/open"):
            self._handle_open_command(command)
            return

    def _handle_suggest_command(self) -> None:
        try:
            suggestions = self._orchestrator.generate_suggestions(project_inspector=self._project_inspector)
            current_project = self._orchestrator.get_current_project_workspace()
            self._record_suggestions_audit_event(
                suggestion_count=len(suggestions),
                current_project_id=current_project.id if current_project is not None else None,
                success=True,
            )
            print(_format_suggestions(suggestions))
        except Exception as error:
            current_project = self._orchestrator.get_current_project_workspace()
            self._record_suggestions_audit_event(
                suggestion_count=0,
                current_project_id=current_project.id if current_project is not None else None,
                success=False,
                error=str(error) or "Suggestion generation failed.",
            )
            print("Suggestions are unavailable right now.")

    def _handle_check_command(self, raw_input_text: str) -> None:
        parts = raw_input_text.strip().split(maxsplit=1)
        if len(parts) != 2:
            print("Unknown check command. Try: /check project, /check memory, /check workflows, /check sessions, /check suggestions, or /check all")
            return
        check_type = parts[1].strip().lower()
        try:
            result = self._orchestrator.run_manual_check(check_type, project_inspector=self._project_inspector)
            self._record_manual_check_audit_event(result=result, success=True)
            print(_format_manual_check(result))
        except ValueError:
            print("Unsupported check type.")
        except Exception as error:
            fallback_result = ManualCheckResult(
                check_id=str(uuid4()),
                check_type=check_type,
                summary="Manual check failed.",
                findings=(str(error) or "Manual check failed.",),
                suggested_commands=(),
                created_at=datetime.now(UTC),
            )
            self._record_manual_check_audit_event(result=fallback_result, success=False)
            print("Manual check failed safely.")

    def _handle_system_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        normalized = command.lower()

        try:
            if normalized == "/system status":
                print(_format_system_status(self._system_inspector.get_status()))
                return
            if normalized == "/system resources":
                print(_format_system_resources(self._system_inspector.get_resources()))
                return
            if normalized.startswith("/system processes"):
                parts = command.split()
                limit = _parse_system_process_limit(parts[2] if len(parts) > 2 else None)
                print(_format_system_processes(self._system_inspector.get_processes(limit=limit)))
                return
            if normalized == "/system context":
                print(_format_system_context(self._system_inspector.get_context()))
                return
        except Exception:
            print("System information is unavailable right now.")
            return

        print("Unknown system command. Try: /system status, /system resources, /system processes, or /system context")

    def _handle_files_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        parts = command.split()
        if len(parts) < 2:
            print("Unknown files command. Try: /files list, /files inspect, /files recent, /files plan, or /files preview organize <location>")
            return

        action = parts[1].lower()
        try:
            if action == "confirm":
                print(self._confirm_pending_file_operation())
                return
            if action == "cancel":
                print(self._cancel_pending_file_operation())
                return
            if action == "list":
                if len(parts) < 3:
                    print("Unsupported location. Try: downloads, desktop, documents, pictures, music, videos, or project.")
                    return
                location = parts[2]
                self._validate_files_location(location)
                limit = _parse_list_limit(parts[3] if len(parts) > 3 else None)
                items = self._file_inspector.list_items(location, limit=limit)
                print(_format_file_list(self._file_location_resolver.normalize(location), items))
                return
            if action == "inspect":
                if len(parts) < 3:
                    print("Unsupported location. Try: downloads, desktop, documents, pictures, music, videos, or project.")
                    return
                location = parts[2]
                self._validate_files_location(location)
                inspection = self._file_inspector.inspect(location)
                print(_format_file_inspection(inspection))
                return
            if action == "plan":
                if len(parts) < 3:
                    print("Unsupported location. Try: downloads, desktop, documents, pictures, music, videos, or project.")
                    return
                location = parts[2]
                self._validate_files_location(location)
                plan = self._file_organization_planner.plan(location, self._file_inspector)
                print(_format_file_organization_plan(plan))
                return
            if action == "recent":
                limit = _parse_list_limit(parts[2] if len(parts) > 2 else None)
                items = self._file_inspector.recent_files(limit=limit)
                print(_format_recent_files(items))
                return
            if action == "preview":
                if len(parts) != 4 or parts[2].lower() != "organize":
                    print("Unknown files command. Try: /files list, /files inspect, /files recent, /files plan, or /files preview organize <location>")
                    return
                location = parts[3]
                self._validate_files_location(location)
                self._pending_file_operation = None
                preview = self._file_operation_previewer.preview_organize(location, self._file_inspector)
                pending_operation = self._build_pending_file_operation(location, preview)
                self._pending_file_operation = pending_operation
                if pending_operation is not None:
                    self._record_file_operation_audit_event(
                        event_type="file_operation_proposal_created",
                        proposal=pending_operation,
                        confirmed=False,
                        success=None,
                    )
                print(_format_file_operation_preview(preview, has_pending_operation=pending_operation is not None))
                return
        except ValueError:
            print("Unsupported location. Try: downloads, desktop, documents, pictures, music, videos, or project.")
            return
        except FileNotFoundError:
            print("Location is unavailable on this system.")
            return
        except PermissionError:
            print("File inspection is unavailable for that location.")
            return
        except OSError:
            print("File inspection failed safely.")
            return
        except Exception:
            print("File inspection failed safely.")
            return

        print("Unknown files command. Try: /files list, /files inspect, /files recent, /files plan, or /files preview organize <location>")

    def _handle_plan_command(self, raw_input_text: str) -> None:
        request = raw_input_text[len("/plan") :].strip()
        if not request:
            print("Usage: /plan <request>")
            return

        try:
            print(_format_action_plan(self._action_planner.plan(request, self._system_inspector)))
        except Exception:
            print(
                _format_action_plan(
                    ActionPlan(
                        request=request,
                        observations=["System data unavailable"],
                        possible_causes=["the request may need a narrower target"],
                        steps=[
                            "Clarify the exact outcome you want.",
                            "Check system resources and top processes.",
                            "Focus on one safe manual change at a time.",
                        ],
                        next_action="Start by clarifying the exact issue or goal.",
                        execution_allowed=False,
                        generated_by="local-action-planner",
                    )
                )
            )

    def _handle_project_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        parts = command.split()
        help_text = (
            "Unknown project command. Try: /project set <name> <path>, /project current, "
            "/project list, /project select <name>, /project brief, /project files, /project recent, "
            "/project memory add <type> <title> <content>, /project memory list [type], "
            "/project memory show <project_memory_id>, or /project memory delete <project_memory_id>"
        )
        if len(parts) < 2:
            print(help_text)
            return

        action = parts[1].lower()
        if action == "memory":
            current_project = self._orchestrator.get_current_project_workspace()
            if current_project is None:
                self._record_project_memory_audit_event(
                    "project_memory_viewed",
                    memory=None,
                    project=None,
                    memory_type=parts[3] if len(parts) > 3 and parts[2].lower() in {"add", "list"} else None,
                    success=False,
                    error="No current project selected.",
                )
                print(self._with_recovery("No current project selected.", operation_type="no_current_project"))
                return
            if len(parts) < 3:
                print(help_text)
                return
            memory_action = parts[2].lower()
            try:
                if memory_action == "add":
                    memory_parts = command.split(maxsplit=5)
                    if len(memory_parts) < 6:
                        print(help_text)
                        return
                    memory_type = memory_parts[3]
                    title = memory_parts[4]
                    content = memory_parts[5]
                    memory = self._orchestrator.add_project_memory(
                        current_project.id,
                        memory_type,
                        title,
                        content,
                    )
                    self._record_project_memory_audit_event(
                        "project_memory_added",
                        memory=memory,
                        project=current_project,
                        success=True,
                    )
                    print(_format_project_memory_saved(memory))
                    return
                if memory_action == "list":
                    memory_type = parts[3] if len(parts) > 3 else None
                    memories = self._orchestrator.list_project_memories(current_project.id, memory_type)
                    for memory in memories:
                        self._record_project_memory_audit_event(
                            "project_memory_viewed",
                            memory=memory,
                            project=current_project,
                            success=True,
                        )
                    print(_format_project_memory_list(memories, project=current_project, memory_type=memory_type))
                    return
                if memory_action == "show":
                    if len(parts) < 4:
                        print(help_text)
                        return
                    memory = self._orchestrator.get_project_memory(parts[3])
                    if memory is None or memory.project_id != current_project.id:
                        self._record_project_memory_audit_event(
                            "project_memory_viewed",
                            memory=None,
                            project=current_project,
                            success=False,
                            error="Project memory not found.",
                        )
                        print(self._with_recovery("Project memory not found.", operation_type="unknown_id", context={"noun": "project memory", "list_command": "/memory review project-memories"}))
                        return
                    self._record_project_memory_audit_event(
                        "project_memory_viewed",
                        memory=memory,
                        project=current_project,
                        success=True,
                    )
                    print(_format_project_memory_detail(memory))
                    return
                if memory_action == "delete":
                    if len(parts) < 4:
                        print(help_text)
                        return
                    memory = self._orchestrator.get_project_memory(parts[3])
                    if memory is None or memory.project_id != current_project.id:
                        self._record_project_memory_audit_event(
                            "project_memory_deleted",
                            memory=None,
                            project=current_project,
                            success=False,
                            error="Project memory not found.",
                        )
                        print(self._with_recovery("Project memory not found.", operation_type="unknown_id", context={"noun": "project memory", "list_command": "/memory review project-memories"}))
                        return
                    deleted = self._orchestrator.delete_project_memory(parts[3])
                    self._record_project_memory_audit_event(
                        "project_memory_deleted",
                        memory=memory,
                        project=current_project,
                        success=deleted,
                        error=None if deleted else "Project memory not found.",
                    )
                    print("Project memory deleted." if deleted else "Project memory not found.")
                    return
            except ValueError as error:
                error_text = str(error)
                if "Project memory type" in error_text:
                    print("Invalid project memory type.")
                    return
                print("Project memory is unavailable right now.")
                return
            except Exception:
                print("Project memory is unavailable right now.")
                return
            print(help_text)
            return
        if action == "set":
            if len(parts) < 4:
                print(help_text)
                return
            raw_name = parts[2]
            raw_path = command.split(None, 3)[3]
            normalized_name = self._project_inspector.normalize_name(raw_name)
            if not self._project_inspector.validate_name(raw_name):
                print("Invalid project name.")
                return
            validated_path = self._project_inspector.validate_project_path(raw_path)
            if validated_path is None:
                print("Unsafe or unsupported project path.")
                return
            workspace = self._orchestrator.save_project_workspace(normalized_name, str(validated_path))
            print(_format_project_saved(workspace))
            return

        if action == "current":
            print(_format_current_project(self._orchestrator.get_current_project_workspace()))
            return

        if action == "list":
            print(_format_project_list(self._orchestrator.list_project_workspaces()))
            return

        if action == "select":
            if len(parts) < 3:
                print(help_text)
                return
            workspace = self._orchestrator.select_project_workspace(self._project_inspector.normalize_name(parts[2]))
            if workspace is None:
                print("Project not found.")
                return
            print(f"Current project set to: {workspace.name}")
            return

        if action == "brief":
            workspace = self._orchestrator.get_current_project_workspace()
            if workspace is None:
                print(self._with_recovery("No current project selected.", operation_type="no_current_project"))
                return
            print(_format_project_brief(self._project_inspector.brief(workspace)))
            return

        if action == "files":
            workspace = self._orchestrator.get_current_project_workspace()
            if workspace is None:
                print(self._with_recovery("No current project selected.", operation_type="no_current_project"))
                return
            limit = _parse_list_limit(parts[2] if len(parts) > 2 else None, default=30)
            print(_format_project_files(self._project_inspector.list_files(workspace, limit=limit)))
            return

        if action == "recent":
            workspace = self._orchestrator.get_current_project_workspace()
            if workspace is None:
                self._record_project_recent_activity_audit_event(
                    summary=None,
                    success=False,
                    error="No current project selected.",
                )
                print(self._with_recovery("No current project selected.", operation_type="no_current_project"))
                return
            limit = _parse_project_recent_limit(parts[2] if len(parts) > 2 else None)
            try:
                summary = self._project_inspector.recent_activity(workspace, limit=limit)
                self._record_project_recent_activity_audit_event(summary=summary, success=True)
                print(_format_project_recent_activity(summary))
            except Exception as error:
                self._record_project_recent_activity_audit_event(
                    summary=None,
                    success=False,
                    project=workspace,
                    error=str(error) or "Project recent activity inspection failed.",
                )
                print("Project recent activity is unavailable right now.")
            return

        print(help_text)

    def _handle_workflow_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        parts = command.split()
        help_text = (
            "Unknown workflow command. Try: /workflow create, /workflow list, /workflow show <id>, "
            "/workflow delete <id>, /workflow templates, /workflow show-template <template_id>, "
            "/workflow create-from-template <template_id> [name], /workflow preview <workflow_id>, "
            "/workflow confirm, /workflow cancel, /workflow patterns, /workflow patterns project, "
            "or /workflow pattern delete <pattern_id>"
        )
        if len(parts) < 2:
            print(help_text)
            return

        action = parts[1].lower()
        if action == "patterns":
            if len(parts) >= 3 and parts[2].lower() == "project":
                project = self._orchestrator.get_current_project_workspace()
                if project is None:
                    self._record_workflow_pattern_audit_event(
                        "workflow_patterns_viewed",
                        pattern=None,
                        success=False,
                        project_id=None,
                        error="No current project selected.",
                    )
                    print("No current project selected.")
                    return
                patterns = self._orchestrator.list_workflow_patterns(project.id)
                for pattern in patterns:
                    self._record_workflow_pattern_audit_event(
                        "workflow_patterns_viewed",
                        pattern=pattern,
                        success=True,
                    )
                print(_format_workflow_pattern_list(patterns, project_only=True))
                return
            patterns = self._orchestrator.list_workflow_patterns()
            for pattern in patterns:
                self._record_workflow_pattern_audit_event(
                    "workflow_patterns_viewed",
                    pattern=pattern,
                    success=True,
                )
            print(_format_workflow_pattern_list(patterns, project_only=False))
            return
        if action == "pattern":
            if len(parts) < 4 or parts[2].lower() != "delete":
                print(help_text)
                return
            pattern = self._orchestrator.get_workflow_pattern(parts[3])
            deleted = self._orchestrator.delete_workflow_pattern(parts[3])
            self._record_workflow_pattern_audit_event(
                "workflow_pattern_deleted",
                pattern=pattern,
                success=deleted,
                error=None if deleted else "Workflow pattern not found.",
            )
            print("Workflow pattern deleted." if deleted else "Workflow pattern not found.")
            return
        if action == "create":
            self._create_workflow_interactive()
            return
        if action == "confirm":
            print(self._confirm_workflow_preview())
            return
        if action == "cancel":
            print(self._cancel_workflow_preview())
            return
        if action == "list":
            print(_format_workflow_list(self._orchestrator.list_workflows()))
            return
        if action == "templates":
            print(_format_workflow_template_list(self._orchestrator.list_workflow_templates()))
            return
        if action == "show-template":
            if len(parts) < 3:
                print(help_text)
                return
            template = self._orchestrator.get_workflow_template(parts[2])
            if template is None:
                print("Workflow template not found.")
                return
            print(_format_workflow_template_detail(template))
            return
        if action == "create-from-template":
            if len(parts) < 3:
                print(help_text)
                return
            template_id = parts[2]
            custom_name = " ".join(parts[3:]).strip() if len(parts) > 3 else None
            current_project = self._orchestrator.get_current_project_workspace()
            project_id = current_project.id if current_project is not None else None
            try:
                workflow = self._orchestrator.create_workflow_from_template(
                    template_id,
                    name=custom_name,
                    project_id=project_id,
                )
            except KeyError:
                print("Workflow template not found.")
                return
            self._record_workflow_audit_event(
                "workflow_created_from_template",
                workflow,
                success=True,
                target=template_id,
            )
            print(_format_workflow_saved(workflow))
            return
        if action == "preview":
            if len(parts) < 3:
                print(help_text)
                return
            workflow = self._orchestrator.get_workflow(parts[2])
            if workflow is None:
                print(self._with_recovery("Workflow not found.", operation_type="unknown_id", context={"noun": "workflow", "list_command": "/workflow list"}))
                return
            project = self._resolve_workflow_project(workflow)
            preview = self._workflow_preview_planner.preview(workflow)
            preview = self._apply_workflow_project_context(preview, project)
            self._pending_workflow_preview = PendingWorkflowPreview(
                preview=preview,
                workflow=workflow,
                project=project,
            )
            self._record_workflow_preview_audit_event(
                event_type="workflow_preview_created",
                pending=self._pending_workflow_preview,
                success=True,
            )
            print(_format_workflow_preview(preview))
            return
        if action == "show":
            if len(parts) < 3:
                print(help_text)
                return
            workflow = self._orchestrator.get_workflow(parts[2])
            if workflow is None:
                print(self._with_recovery("Workflow not found.", operation_type="unknown_id", context={"noun": "workflow", "list_command": "/workflow list"}))
                return
            self._record_workflow_audit_event("workflow_viewed", workflow, success=True)
            print(_format_workflow_detail(workflow))
            return
        if action == "delete":
            if len(parts) < 3:
                print(help_text)
                return
            workflow = self._orchestrator.get_workflow(parts[2])
            if workflow is None:
                print(self._with_recovery("Workflow not found.", operation_type="unknown_id", context={"noun": "workflow", "list_command": "/workflow list"}))
                return
            deleted = self._orchestrator.delete_workflow(parts[2])
            self._record_workflow_audit_event("workflow_deleted", workflow, success=deleted)
            print("Workflow deleted." if deleted else "Workflow not found.")
            return

        print(help_text)

    def _handle_workspace_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip().lower()
        help_text = "Unknown workspace command. Try: /workspace plan"
        if command != "/workspace plan":
            print(help_text)
            return

        project = self._orchestrator.get_current_project_workspace()
        if project is None:
            self._record_workspace_plan_audit_event(
                plan=None,
                success=False,
                error="No current project selected.",
            )
            print(self._with_recovery("No current project selected.", operation_type="no_current_project"))
            return

        try:
            brief = self._project_inspector.brief(project)
            plan = self._workspace_preparation_planner.plan(project=project, brief=brief)
            self._last_workspace_plan = plan
            self._record_workspace_plan_audit_event(plan=plan, success=True)
            print(_format_workspace_preparation_plan(plan))
        except Exception as error:
            self._record_workspace_plan_audit_event(
                plan=None,
                success=False,
                project=project,
                error=str(error) or "Workspace planning failed.",
            )
            print("Workspace planning failed safely.")

    def _handle_session_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        parts = command.split()
        help_text = (
            "Unknown session command. Try: /session profiles, /session suggestions, "
            "/session save-suggestion <suggestion_id> [name], /session show <profile_id>, or /session delete <profile_id>"
        )
        if len(parts) < 2:
            print(help_text)
            return

        action = parts[1].lower()
        if action == "profiles":
            print(_format_session_profiles(self._orchestrator.list_session_profiles()))
            return
        if action == "suggestions":
            print(_format_session_profile_suggestions(self._orchestrator.list_session_profile_suggestions()))
            return
        if action == "save-suggestion":
            if len(parts) < 3:
                print(help_text)
                return
            suggestion_id = parts[2]
            custom_name = " ".join(parts[3:]).strip() if len(parts) > 3 else None
            current_project = self._orchestrator.get_current_project_workspace()
            project_id = current_project.id if current_project is not None else None
            try:
                profile = self._orchestrator.save_session_profile_suggestion(
                    suggestion_id,
                    name=custom_name,
                    project_id=project_id,
                )
            except KeyError:
                print("Session profile suggestion not found.")
                return
            self._record_session_profile_audit_event("session_profile_created", profile, success=True)
            print(_format_session_profile_saved(profile))
            return
        if action == "show":
            if len(parts) < 3:
                print(help_text)
                return
            profile = self._orchestrator.get_session_profile(parts[2])
            if profile is None:
                print(self._with_recovery("Session profile not found.", operation_type="unknown_id", context={"noun": "session profile", "list_command": "/session profiles"}))
                return
            self._record_session_profile_audit_event("session_profile_viewed", profile, success=True)
            print(_format_session_profile_detail(profile))
            return
        if action == "delete":
            if len(parts) < 3:
                print(help_text)
                return
            profile = self._orchestrator.get_session_profile(parts[2])
            if profile is None:
                print(self._with_recovery("Session profile not found.", operation_type="unknown_id", context={"noun": "session profile", "list_command": "/session profiles"}))
                return
            deleted = self._orchestrator.delete_session_profile(parts[2])
            self._record_session_profile_audit_event("session_profile_deleted", profile, success=deleted)
            print("Session profile deleted." if deleted else "Session profile not found.")
            return

        print(help_text)

    def _handle_routine_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip()
        parts = command.split()
        help_text = "Unknown routine command. Try: /routine create, /routine list, /routine show <routine_id>, or /routine delete <routine_id>"
        if len(parts) < 2:
            print(help_text)
            return

        action = parts[1].lower()
        if action == "create":
            self._create_routine_interactive()
            return
        if action == "list":
            print(_format_routine_list(self._orchestrator.list_routines()))
            return
        if action == "show":
            if len(parts) < 3:
                print(help_text)
                return
            routine = self._orchestrator.get_routine(parts[2])
            if routine is None:
                print(self._with_recovery("Routine not found.", operation_type="unknown_id", context={"noun": "routine", "list_command": "/routine list"}))
                return
            self._record_routine_audit_event("routine_viewed", routine, success=True)
            print(_format_routine_detail(routine))
            return
        if action == "delete":
            if len(parts) < 3:
                print(help_text)
                return
            routine = self._orchestrator.get_routine(parts[2])
            if routine is None:
                print(self._with_recovery("Routine not found.", operation_type="unknown_id", context={"noun": "routine", "list_command": "/routine list"}))
                return
            deleted = self._orchestrator.delete_routine(parts[2])
            self._record_routine_audit_event("routine_deleted", routine, success=deleted)
            print("Routine deleted." if deleted else "Routine not found.")
            return

        print(help_text)

    def _create_workflow_interactive(self) -> None:
        name = input("Workflow name: ").strip()
        description = input("Workflow description: ").strip()
        steps_text = input("Workflow steps JSON: ").strip()
        tags_text = input("Workflow tags (comma-separated, optional): ").strip()

        try:
            steps_raw = json.loads(steps_text)
            if not isinstance(steps_raw, list):
                raise ValueError("Workflow steps must be a list.")
        except Exception:
            print("Invalid workflow structure.")
            return

        current_project = self._orchestrator.get_current_project_workspace()
        project_id = current_project.id if current_project is not None else None
        tags = tuple(tag.strip() for tag in tags_text.split(",") if tag.strip()) if tags_text else ()
        try:
            workflow = self._orchestrator.create_workflow(
                name=name,
                description=description,
                steps=steps_raw,
                project_id=project_id,
                tags=tags,
            )
        except Exception:
            print("Invalid workflow structure.")
            return

        self._record_workflow_audit_event("workflow_created", workflow, success=True)
        print(_format_workflow_saved(workflow))

    def _create_routine_interactive(self) -> None:
        name = input("Routine name: ").strip()
        description = input("Routine description: ").strip()
        steps_text = input("Routine steps JSON: ").strip()
        tags_text = input("Routine tags (comma-separated, optional): ").strip()

        try:
            steps_raw = json.loads(steps_text)
            if not isinstance(steps_raw, list):
                raise ValueError("Routine steps must be a list.")
        except Exception:
            print("Invalid routine structure.")
            return

        tags = tuple(tag.strip() for tag in tags_text.split(",") if tag.strip()) if tags_text else ()
        try:
            routine = self._orchestrator.create_routine(
                name=name,
                description=description,
                steps=steps_raw,
                tags=tags,
            )
        except Exception:
            print("Invalid routine structure.")
            return

        self._record_routine_audit_event("routine_created", routine, success=True)
        print(_format_routine_saved(routine))

    def _resolve_workflow_project(self, workflow: WorkflowRecord) -> ProjectWorkspace | None:
        if workflow.associated_project_id:
            for workspace in self._orchestrator.list_project_workspaces():
                if workspace.id == workflow.associated_project_id:
                    return workspace
            return None
        return self._orchestrator.get_current_project_workspace()

    def _apply_workflow_project_context(
        self,
        preview: WorkflowPreview,
        project: ProjectWorkspace | None,
    ) -> WorkflowPreview:
        if project is not None:
            return preview
        adjusted_steps: list[WorkflowPreviewStep] = []
        for step in preview.steps:
            if step.original_step_type == "open_allowed_app":
                adjusted_steps.append(step)
                continue
            adjusted_steps.append(
                replace(
                    step,
                    status="blocked",
                    reason="project context unavailable",
                    mapped_action=step.mapped_action,
                )
            )
        return replace(preview, steps=tuple(adjusted_steps))

    def _confirm_workflow_preview(self) -> str:
        pending = self._pending_workflow_preview
        if pending is None:
            return self._with_recovery("No pending workflow preview. Run /workflow preview <workflow_id> first.", operation_type="no_pending_workflow_preview")

        refreshed_workflow = self._orchestrator.get_workflow(pending.workflow.workflow_id)
        if refreshed_workflow is None:
            self._record_workflow_preview_audit_event(
                event_type="workflow_execution_failed",
                pending=pending,
                success=False,
                error="Workflow no longer exists.",
            )
            self._pending_workflow_preview = None
            return "Workflow no longer exists."

        refreshed_project = self._resolve_workflow_project(refreshed_workflow)
        refreshed_pending = PendingWorkflowPreview(
            preview=self._apply_workflow_project_context(pending.preview, refreshed_project),
            workflow=refreshed_workflow,
            project=refreshed_project,
        )
        self._record_workflow_preview_audit_event(
            event_type="workflow_execution_confirmed",
            pending=refreshed_pending,
            success=True,
        )
        result = self._manual_workflow_executor.execute(refreshed_pending)
        skipped_count = sum(1 for step_result in result.step_results if step_result.status == "skipped")
        pattern = self._orchestrator.record_workflow_result(
            refreshed_workflow.workflow_id,
            refreshed_workflow.name,
            refreshed_project.id if refreshed_project is not None else refreshed_workflow.associated_project_id,
            result.status,
            skipped_count,
        )
        self._record_workflow_pattern_audit_event(
            "workflow_pattern_recorded",
            pattern=pattern,
            success=True,
        )
        self._record_workflow_step_events(refreshed_pending, result)
        if result.status == "failed":
            self._record_workflow_preview_audit_event(
                event_type="workflow_execution_failed",
                pending=refreshed_pending,
                success=False,
                execution_id=result.execution_id,
                error="Workflow execution failed.",
            )
        self._pending_workflow_preview = None
        return _format_workflow_execution_result(result)

    def _cancel_workflow_preview(self) -> str:
        pending = self._pending_workflow_preview
        if pending is None:
            return "No pending workflow preview to cancel."
        self._record_workflow_preview_audit_event(
            event_type="workflow_preview_cancelled",
            pending=pending,
            success=False,
        )
        self._pending_workflow_preview = None
        return "Pending workflow preview cancelled."

    def _handle_open_command(self, raw_input_text: str) -> None:
        raw_target = raw_input_text[len("/open") :].strip()
        if not raw_target:
            print("Usage: /open <app_name>")
            return
        if not _is_safe_open_target(raw_target):
            print("Unsupported or unsafe application name.")
            return

        resolution = self._resolve_app_target(raw_target)
        if resolution.ambiguous:
            print("Ambiguous application alias. Use a more specific app name.")
            return

        resolved = resolution.resolved_app
        if resolved is None:
            print("Unsupported or unavailable application.")
            return
        if not self._is_preview_available(resolved):
            print(self._with_recovery(
                "Application is allowlisted but not available on this system.",
                operation_type="app_unavailable",
                context={"app_name": resolved.name, "command_name": resolved.command},
            ))
            return

        self._pending_execution_proposal = PendingExecutionProposal.create(
            action_type="application.launch",
            target=resolved.name,
            resolved_command=resolved.command,
            risk_level="low",
            requires_confirmation=True,
        )
        self._record_execution_audit_event(
            event_type="proposal_created",
            proposal=self._pending_execution_proposal,
            confirmed=False,
            success=None,
        )
        print(_format_execution_preview(self._pending_execution_proposal, requested_target=resolution.matched_input))

    def _confirm_pending_execution(self) -> str:
        proposal = self._pending_execution_proposal
        if proposal is None:
            self._record_execution_audit_event(
                event_type="confirm_without_proposal",
                proposal=None,
                confirmed=False,
                success=False,
            )
            return "No pending execution. Run /open <app_name> first."

        self._record_execution_audit_event(
            event_type="confirm_requested",
            proposal=proposal,
            confirmed=True,
            success=None,
        )
        resolved = self._app_allowlist.resolve(proposal.target)
        if resolved is None:
            self._pending_execution_proposal = None
            self._record_execution_audit_event(
                event_type="execution_failed",
                proposal=proposal,
                confirmed=True,
                success=False,
                error="Unsupported or unavailable application.",
            )
            return "Unsupported or unavailable application."

        result = self._application_launcher.open_app(resolved)
        self._pending_execution_proposal = None
        if result.success:
            self._record_execution_audit_event(
                event_type="execution_succeeded",
                proposal=proposal,
                confirmed=True,
                success=True,
            )
            return f"Opened application: {resolved.name}"
        self._record_execution_audit_event(
            event_type="execution_failed",
            proposal=proposal,
            confirmed=True,
            success=False,
            error=result.error,
        )
        return result.error or f"Failed to open application: {resolved.name}"

    def _cancel_pending_execution(self) -> str:
        proposal = self._pending_execution_proposal
        if proposal is None:
            return "No pending execution to cancel."
        self._record_execution_audit_event(
            event_type="proposal_cancelled",
            proposal=proposal,
            confirmed=False,
            success=False,
        )
        self._pending_execution_proposal = None
        return "Pending execution cancelled."

    def _handle_execution_command(self, raw_input_text: str) -> None:
        command = raw_input_text.strip().lower()

        try:
            if command == "/execution history":
                events = self._orchestrator.get_execution_audit_events_by_session(self._session_id)
                print(_format_execution_history(events))
                return
            if command == "/execution history all":
                events = self._orchestrator.get_recent_execution_audit_events()
                print(_format_execution_history(events))
                return
            if command == "/execution last":
                event = self._orchestrator.get_last_execution_audit_event()
                print(_format_last_execution_event(event))
                return
        except Exception:
            print("Execution audit is unavailable right now.")
            return

        print("Unknown execution command. Try: /execution history, /execution history all, or /execution last")

    def _confirm_task_cleanup(self) -> str:
        proposal = self._pending_task_cleanup
        if proposal is None or not proposal.remove_task_ids:
            return "No pending cleanup. Run /tasks cleanup-preview first."

        deleted = self._orchestrator.delete_local_tasks_by_ids(list(proposal.remove_task_ids))
        missing = max(len(proposal.remove_task_ids) - deleted, 0)
        self._clear_pending_task_cleanup()

        if missing <= 0:
            return f"Removed {deleted} duplicate task." if deleted == 1 else f"Removed {deleted} duplicate tasks."
        prefix = f"Removed {deleted} duplicate task." if deleted == 1 else f"Removed {deleted} duplicate tasks."
        suffix = "task could not be removed." if missing == 1 else "tasks could not be removed."
        return f"{prefix} {missing} {suffix}"

    def _clear_pending_task_cleanup(self) -> None:
        self._pending_task_cleanup = None

    def _confirm_pending_file_operation(self) -> str:
        proposal = self._pending_file_operation
        if proposal is None:
            return "No pending file operation. Run /files preview organize <location> first."

        current_root = self._file_location_resolver.resolve(proposal.location_key)
        if current_root is None or current_root.resolve() != proposal.root_path.resolve():
            self._pending_file_operation = None
            self._record_file_operation_audit_event(
                event_type="file_operation_failed",
                proposal=proposal,
                confirmed=True,
                success=False,
                error="Previewed location is no longer valid.",
            )
            return _format_file_operation_result(
                FileOperationResult(
                    created_folders=0,
                    moved_files=0,
                    skipped=["Previewed location is no longer valid."],
                    success=False,
                    error="Previewed location is no longer valid.",
                )
            )

        self._record_file_operation_audit_event(
            event_type="file_operation_confirm_requested",
            proposal=proposal,
            confirmed=True,
            success=None,
        )
        result = self._file_operation_executor.execute(proposal)
        self._pending_file_operation = None
        if result.success:
            self._record_file_operation_audit_event(
                event_type="file_operation_succeeded",
                proposal=proposal,
                confirmed=True,
                success=True,
            )
        else:
            error = result.error or "File operation failed."
            self._record_file_operation_audit_event(
                event_type="file_operation_failed",
                proposal=proposal,
                confirmed=True,
                success=False,
                error=error,
            )
        return _format_file_operation_result(result)

    def _cancel_pending_file_operation(self) -> str:
        proposal = self._pending_file_operation
        if proposal is None:
            return "No pending file operation to cancel."
        self._record_file_operation_audit_event(
            event_type="file_operation_cancelled",
            proposal=proposal,
            confirmed=False,
            success=False,
        )
        self._pending_file_operation = None
        return "Pending file operation cancelled."

    def _record_execution_audit_event(
        self,
        *,
        event_type: str,
        proposal: PendingExecutionProposal | None,
        confirmed: bool | None,
        success: bool | None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=proposal.id if proposal is not None else None,
            event_type=event_type,
            action_type=proposal.action_type if proposal is not None else None,
            target=proposal.target if proposal is not None else None,
            resolved_command=proposal.resolved_command if proposal is not None else None,
            risk_level=proposal.risk_level if proposal is not None else None,
            requires_confirmation=proposal.requires_confirmation if proposal is not None else None,
            confirmed=confirmed,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_file_operation_audit_event(
        self,
        *,
        event_type: str,
        proposal: PendingFileOperation,
        confirmed: bool | None,
        success: bool | None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=proposal.id,
            event_type=event_type,
            action_type="file.organize",
            target=proposal.location_key,
            resolved_command="move_files_previewed",
            risk_level="medium",
            requires_confirmation=True,
            confirmed=confirmed,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_workflow_audit_event(
        self,
        event_type: str,
        workflow: WorkflowRecord,
        *,
        success: bool,
        target: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=workflow.workflow_id,
            event_type=event_type,
            action_type="workflow.memory",
            target=target or workflow.name,
            resolved_command=workflow.associated_project_id,
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_workspace_plan_audit_event(
        self,
        *,
        plan: WorkspacePreparationPlan | None,
        success: bool,
        project: ProjectWorkspace | None = None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=plan.plan_id if plan is not None else str(uuid4()),
            event_type="workspace_plan_created",
            action_type="workspace.plan",
            target=plan.project_id if plan is not None else (project.id if project is not None else None),
            resolved_command=plan.project_path if plan is not None else (project.path if project is not None else None),
            risk_level=plan.detected_project_type if plan is not None else None,
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_session_profile_audit_event(
        self,
        event_type: str,
        profile: SessionProfileRecord,
        *,
        success: bool,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=profile.profile_id,
            event_type=event_type,
            action_type="session.profile",
            target=profile.name,
            resolved_command=profile.associated_project_id,
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_preference_audit_event(
        self,
        event_type: str,
        *,
        preference: PreferenceRecord | None,
        success: bool,
        category: str | None = None,
        key: str | None = None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=preference.preference_id if preference is not None else str(uuid4()),
            event_type=event_type,
            action_type="preference.memory",
            target=preference.key if preference is not None else key,
            resolved_command=preference.category if preference is not None else category,
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_workflow_preview_audit_event(
        self,
        *,
        event_type: str,
        pending: PendingWorkflowPreview,
        success: bool,
        execution_id: str | None = None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=pending.preview.preview_id,
            event_type=event_type,
            action_type="workflow.execute",
            target=pending.workflow.workflow_id,
            resolved_command=execution_id or pending.workflow.associated_project_id,
            risk_level="low",
            requires_confirmation=True,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_workflow_step_events(
        self,
        pending: PendingWorkflowPreview,
        result: WorkflowExecutionResult,
    ) -> None:
        for step_result in result.step_results:
            event_type = {
                "executed": "workflow_step_executed",
                "skipped": "workflow_step_skipped",
                "failed": "workflow_execution_failed",
            }.get(step_result.status, "workflow_step_skipped")
            event = ExecutionAuditEvent.create(
                session_id=self._session_id,
                proposal_id=pending.preview.preview_id,
                event_type=event_type,
                action_type=step_result.step_type,
                target=pending.workflow.workflow_id,
                resolved_command=result.execution_id,
                risk_level=step_result.step_id,
                requires_confirmation=True,
                confirmed=True,
                success=step_result.status == "executed",
                error=step_result.message if step_result.status != "executed" else None,
            )
            self._orchestrator.record_execution_audit_event(event)

    def _record_project_recent_activity_audit_event(
        self,
        *,
        summary: RecentProjectActivitySummary | None,
        success: bool,
        project: ProjectWorkspace | None = None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=summary.summary_id if summary is not None else str(uuid4()),
            event_type="project_recent_activity_viewed",
            action_type="project.recent_activity",
            target=summary.project_id if summary is not None else (project.id if project is not None else None),
            resolved_command=summary.project_path if summary is not None else (project.path if project is not None else None),
            risk_level=str(len(summary.items)) if summary is not None else None,
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_project_memory_audit_event(
        self,
        event_type: str,
        *,
        memory: ProjectMemoryRecord | None,
        project: ProjectWorkspace | None,
        success: bool,
        memory_type: str | None = None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=memory.project_memory_id if memory is not None else str(uuid4()),
            event_type=event_type,
            action_type="project.memory",
            target=memory.project_id if memory is not None else (project.id if project is not None else None),
            resolved_command=memory.memory_type if memory is not None else memory_type,
            risk_level=memory.title if memory is not None else None,
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_workflow_pattern_audit_event(
        self,
        event_type: str,
        *,
        pattern: WorkflowPatternRecord | None,
        success: bool,
        project_id: str | None = None,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=pattern.pattern_id if pattern is not None else str(uuid4()),
            event_type=event_type,
            action_type="workflow.pattern",
            target=pattern.workflow_id if pattern is not None else None,
            resolved_command=pattern.associated_project_id if pattern is not None else project_id,
            risk_level=pattern.workflow_name if pattern is not None else None,
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_routine_audit_event(
        self,
        event_type: str,
        routine: RoutineRecord,
        *,
        success: bool,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=routine.routine_id,
            event_type=event_type,
            action_type="routine.memory",
            target=routine.name,
            resolved_command=str(len(routine.steps)),
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_contact_audit_event(
        self,
        event_type: str,
        *,
        contact: ContactMemoryRecord,
        success: bool,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=contact.contact_id,
            event_type=event_type,
            action_type="contact.memory",
            target=contact.display_name,
            resolved_command=contact.preferred_channel,
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_memory_governance_audit_event(
        self,
        event_type: str,
        *,
        scope: str | None,
        target: str | None,
        success: bool,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=str(uuid4()),
            event_type=event_type,
            action_type="memory.governance",
            target=target,
            resolved_command=scope,
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_suggestions_audit_event(
        self,
        *,
        suggestion_count: int,
        current_project_id: str | None,
        success: bool,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=str(uuid4()),
            event_type="suggestions_generated",
            action_type="suggestion.engine",
            target=current_project_id,
            resolved_command=str(suggestion_count),
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_manual_check_audit_event(self, *, result: ManualCheckResult, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=result.check_id,
            event_type="manual_check_run",
            action_type="manual.check",
            target=result.check_type,
            resolved_command=str(len(result.findings)),
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=None if success else result.summary,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_recovery_explanation_audit_event(self, *, operation_type: str, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=str(uuid4()),
            event_type="recovery_explanation_generated",
            action_type="recovery.explainer",
            target=operation_type,
            resolved_command=None,
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_assistant_plan_audit_event(self, *, plan: AssistantPlan, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=plan.assistant_plan_id,
            event_type="assistant_plan_created",
            action_type="assistant.plan",
            target=plan.current_project_id,
            resolved_command=str(len(plan.recommended_steps)),
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_capability_plan_audit_event(self, *, plan: CapabilityPlan, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=plan.capability_plan_id,
            event_type="capability_plan_created",
            action_type="capability.plan",
            target=plan.original_request,
            resolved_command=str(len(plan.capabilities)),
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_web_research_plan_audit_event(self, *, plan: WebResearchPlan, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=plan.research_plan_id,
            event_type="web_research_plan_created",
            action_type="research.plan",
            target=plan.original_request,
            resolved_command=plan.expected_answer_type,
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_browser_task_plan_audit_event(self, *, plan: BrowserTaskPlan, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=plan.browser_plan_id,
            event_type="browser_task_plan_created",
            action_type="browser.plan",
            target=plan.original_request,
            resolved_command=plan.target_site,
            risk_level=plan.risk_level,
            requires_confirmation=False,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_sensitive_policy_audit_event(self, *, result: SensitiveActionPolicyResult, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=result.policy_result_id,
            event_type="sensitive_policy_checked",
            action_type="policy.check",
            target=result.original_request,
            resolved_command=result.sensitivity_level,
            risk_level=result.sensitivity_level,
            requires_confirmation=result.requires_confirmation,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_maintenance_plan_audit_event(self, *, plan: SystemMaintenancePlan, success: bool) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=plan.maintenance_plan_id,
            event_type="maintenance_plan_created",
            action_type="maintenance.plan",
            target=plan.original_request,
            resolved_command=plan.maintenance_type,
            risk_level=plan.policy_result.sensitivity_level,
            requires_confirmation=plan.policy_result.requires_confirmation,
            confirmed=True,
            success=success,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_prompt_evaluation_audit_event(
        self,
        *,
        event_type: str,
        record: PromptEvaluationRecord,
        success: bool,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=record.eval_id,
            event_type=event_type,
            action_type="prompt.evaluation",
            target=record.router_route_type,
            resolved_command=record.router_command,
            risk_level=record.failure_type or "low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _record_prompt_failure_analysis_audit_event(
        self,
        *,
        event_type: str,
        analysis: PromptFailureAnalysis,
        success: bool,
        error: str | None = None,
    ) -> None:
        event = ExecutionAuditEvent.create(
            session_id=self._session_id,
            proposal_id=analysis.analysis_id,
            event_type=event_type,
            action_type="prompt.failure_analysis",
            target=str(analysis.total_evaluations),
            resolved_command=str(len(analysis.top_failure_types)),
            risk_level="low",
            requires_confirmation=False,
            confirmed=True,
            success=success,
            error=error,
        )
        self._orchestrator.record_execution_audit_event(event)

    def _with_recovery(
        self,
        message: str,
        *,
        operation_type: str,
        original_request: str | None = None,
        context: dict[str, object] | None = None,
    ) -> str:
        explanation = self._recovery_explainer.explain(
            operation_type=operation_type,
            original_request=original_request,
            failure_message=message,
            context=context,
        )
        self._record_recovery_explanation_audit_event(operation_type=operation_type, success=True)
        return f"{message}\n\n{_format_recovery_explanation(explanation)}"

    def _infer_recovery_context(self, failure_text: str) -> tuple[str, dict[str, object]]:
        normalized = " ".join(failure_text.strip().lower().split())
        if "allowlisted but not available" in normalized or "not installed" in normalized:
            return "app_unavailable", {"app_name": "that app", "command_name": "configured command"}
        if normalized.startswith("no pending workflow preview"):
            return "no_pending_workflow_preview", {}
        if normalized.startswith("no current project selected"):
            return "no_current_project", {}
        if "not found" in normalized:
            if "workflow" in normalized:
                return "unknown_id", {"noun": "workflow", "list_command": "/workflow list"}
            if "session profile" in normalized:
                return "unknown_id", {"noun": "session profile", "list_command": "/session profiles"}
            if "memory" in normalized:
                return "unknown_id", {"noun": "memory item", "list_command": "/memory overview"}
            return "unknown_id", {"noun": "saved item", "list_command": "/check all"}
        if "could not complete" in normalized or "did not return a response" in normalized:
            return "empty_response", {}
        return "unknown_failure", {}

    def _build_memory_overview(self) -> dict[str, int]:
        current_project = self._orchestrator.get_current_project_workspace()
        project_workspaces = self._orchestrator.list_project_workspaces()
        project_memories = sum(len(self._orchestrator.list_project_memories(project.id)) for project in project_workspaces)
        conversation_stats = self._orchestrator.get_conversation_stats(current_session_id=self._session_id)
        return {
            "conversation_turns": int(conversation_stats.get("total_turns", 0) or 0),
            "preferences": len(self._orchestrator.list_preferences()),
            "project_workspaces": len(project_workspaces),
            "project_memories": project_memories,
            "workflows": len(self._orchestrator.list_workflows()),
            "workflow_patterns": len(self._orchestrator.list_workflow_patterns()),
            "session_profiles": len(self._orchestrator.list_session_profiles()),
            "tasks": len(self._orchestrator.list_local_tasks(limit=500)),
            "notes": len(self._orchestrator.list_notes(limit=500)),
            "current_project_attached": 1 if current_project is not None else 0,
        }

    def _handle_memory_review(self, review_type: str) -> str | None:
        if review_type == "preferences":
            preferences = self._orchestrator.list_preferences()
            for preference in preferences:
                self._record_memory_governance_audit_event(
                    "memory_review_viewed",
                    scope=review_type,
                    target=preference.preference_id,
                    success=True,
                )
            return _format_preference_list(preferences)
        if review_type == "projects":
            projects = self._orchestrator.list_project_workspaces()
            for project in projects:
                self._record_memory_governance_audit_event(
                    "memory_review_viewed",
                    scope=review_type,
                    target=project.id,
                    success=True,
                )
            return _format_project_list(projects)
        if review_type == "project-memories":
            projects = self._orchestrator.list_project_workspaces()
            memories = tuple(memory for project in projects for memory in self._orchestrator.list_project_memories(project.id))
            for memory in memories:
                self._record_memory_governance_audit_event(
                    "memory_review_viewed",
                    scope=review_type,
                    target=memory.project_memory_id,
                    success=True,
                )
            return _format_memory_review_project_memories(memories)
        if review_type == "workflows":
            workflows = self._orchestrator.list_workflows()
            for workflow in workflows:
                self._record_memory_governance_audit_event(
                    "memory_review_viewed",
                    scope=review_type,
                    target=workflow.workflow_id,
                    success=True,
                )
            return _format_workflow_list(workflows)
        if review_type == "workflow-patterns":
            patterns = self._orchestrator.list_workflow_patterns()
            for pattern in patterns:
                self._record_memory_governance_audit_event(
                    "memory_review_viewed",
                    scope=review_type,
                    target=pattern.pattern_id,
                    success=True,
                )
            return _format_workflow_pattern_list(patterns, project_only=False)
        if review_type == "sessions":
            profiles = self._orchestrator.list_session_profiles()
            for profile in profiles:
                self._record_memory_governance_audit_event(
                    "memory_review_viewed",
                    scope=review_type,
                    target=profile.profile_id,
                    success=True,
                )
            return _format_session_profiles(profiles)
        self._record_memory_governance_audit_event(
            "memory_review_viewed",
            scope=review_type,
            target=None,
            success=False,
            error="Unsupported memory review type.",
        )
        return None

    def _build_memory_delete_preview(self, memory_type: str, item_id: str) -> PendingMemoryDeletion | None:
        normalized_id = item_id.strip()
        if not normalized_id:
            return None
        if memory_type == "preferences":
            item = next((preference for preference in self._orchestrator.list_preferences() if preference.preference_id == normalized_id), None)
            if item is None:
                return None
            return PendingMemoryDeletion(datetime.now(UTC), memory_type, normalized_id, f"Preference: {item.key}")
        if memory_type == "project-memories":
            item = self._orchestrator.get_project_memory(normalized_id)
            if item is None:
                return None
            return PendingMemoryDeletion(datetime.now(UTC), memory_type, normalized_id, f"Project memory: {item.title}")
        if memory_type == "workflows":
            item = self._orchestrator.get_workflow(normalized_id)
            if item is None:
                return None
            return PendingMemoryDeletion(datetime.now(UTC), memory_type, normalized_id, f"Workflow: {item.name}")
        if memory_type == "workflow-patterns":
            item = self._orchestrator.get_workflow_pattern(normalized_id)
            if item is None:
                return None
            return PendingMemoryDeletion(datetime.now(UTC), memory_type, normalized_id, f"Workflow pattern: {item.workflow_name}")
        if memory_type == "session-profiles":
            item = self._orchestrator.get_session_profile(normalized_id)
            if item is None:
                return None
            return PendingMemoryDeletion(datetime.now(UTC), memory_type, normalized_id, f"Session profile: {item.name}")
        return None

    def _confirm_memory_delete(self) -> str:
        pending = self._pending_memory_deletion
        if pending is None:
            return "No pending memory deletion."
        deleted = False
        if pending.memory_type == "preferences":
            deleted = self._orchestrator.delete_preference(pending.item_id)
        elif pending.memory_type == "project-memories":
            deleted = self._orchestrator.delete_project_memory(pending.item_id)
        elif pending.memory_type == "workflows":
            deleted = self._orchestrator.delete_workflow(pending.item_id)
        elif pending.memory_type == "workflow-patterns":
            deleted = self._orchestrator.delete_workflow_pattern(pending.item_id)
        elif pending.memory_type == "session-profiles":
            deleted = self._orchestrator.delete_session_profile(pending.item_id)
        if not deleted:
            self._record_memory_governance_audit_event(
                "memory_delete_failed",
                scope=pending.memory_type,
                target=pending.item_id,
                success=False,
                error="Memory item not found.",
            )
            self._pending_memory_deletion = None
            return "Memory item not found."
        self._record_memory_governance_audit_event(
            "memory_delete_confirmed",
            scope=pending.memory_type,
            target=pending.item_id,
            success=True,
        )
        self._pending_memory_deletion = None
        return "Memory deletion confirmed."

    def _cancel_memory_delete(self) -> str:
        pending = self._pending_memory_deletion
        if pending is None:
            return "No pending memory deletion to cancel."
        self._record_memory_governance_audit_event(
            "memory_delete_cancelled",
            scope=pending.memory_type,
            target=pending.item_id,
            success=True,
        )
        self._pending_memory_deletion = None
        return "Pending memory deletion cancelled."

    def _resolve_app_target(self, raw_target: str) -> AppResolution:
        if hasattr(self._app_allowlist, "resolve_match"):
            return self._app_allowlist.resolve_match(raw_target)
        resolved = self._app_allowlist.resolve(raw_target)
        return AppResolution(
            resolved_app=resolved,
            matched_input=" ".join(raw_target.strip().lower().split()),
            ambiguous=False,
        )

    def _is_preview_available(self, resolved_app) -> bool:
        if shutil.which(resolved_app.command):
            return True
        if resolved_app.platform == "windows" and resolved_app.command.lower() in _KNOWN_WINDOWS_BUILTINS:
            return True
        return False

    def _validate_files_location(self, location: str) -> None:
        if not self._file_location_resolver.validate_location_key(location):
            raise ValueError("unsupported")
        if self._file_location_resolver.resolve(location) is None:
            raise ValueError("unsupported")

    def _build_pending_file_operation(self, location: str, preview: FileOperationPreview) -> PendingFileOperation | None:
        if not preview.files_to_move:
            return None
        root_path = self._file_location_resolver.resolve(location)
        if root_path is None:
            return None
        moves = [
            PendingFileMove(
                source_path=root_path / move.source_name,
                target_path=root_path / move.target_folder / move.target_name,
                source_name=move.source_name,
                target_folder=move.target_folder,
                target_name=move.target_name,
                reason=move.reason,
            )
            for move in preview.files_to_move
        ]
        return PendingFileOperation.create(
            location_key=self._file_location_resolver.normalize(location),
            root_path=root_path,
            folders_to_create=list(preview.folders_to_create),
            moves=moves,
        )


def _format_history(turns: tuple[ConversationTurn, ...]) -> str:
    blocks: list[str] = []
    for turn in reversed(turns):
        assistant_line = turn.assistant_response or f"(failed) {turn.error or 'No response recorded.'}"
        raw_timestamp = serialize_utc_timestamp(turn.created_at)
        display_timestamp = raw_timestamp.split(".")[0] + "Z" if "." in raw_timestamp else raw_timestamp
        blocks.append(
            "\n".join(
                [
                    f"[{display_timestamp}]",
                    f"You: {turn.user_message}",
                    f"LEO: {assistant_line}",
                ]
            )
        )
    return "\n\n".join(blocks)


def _format_memory_stats(stats: dict[str, object]) -> str:
    lines = [
        "Memory stats:",
        f"Database: {stats.get('database_path') or 'unknown'}",
        f"Total turns: {int(stats.get('total_turns') or 0)}",
        f"Total sessions: {int(stats.get('total_sessions') or 0)}",
        f"Successful turns: {int(stats.get('successful_turns') or 0)}",
        f"Failed turns: {int(stats.get('failed_turns') or 0)}",
        f"Current session turns: {int(stats.get('current_session_turns') or 0)}",
        f"Oldest turn: {stats.get('oldest_turn') or 'n/a'}",
        f"Newest turn: {stats.get('newest_turn') or 'n/a'}",
    ]
    return "\n".join(lines)


def _format_memory_overview(overview: dict[str, int]) -> str:
    lines = [
        "Memory overview:",
        f"Conversation turns: {overview['conversation_turns']}",
        f"Preferences: {overview['preferences']}",
        f"Project workspaces: {overview['project_workspaces']}",
        f"Project memories: {overview['project_memories']}",
        f"Workflows: {overview['workflows']}",
        f"Workflow patterns: {overview['workflow_patterns']}",
        f"Session profiles: {overview['session_profiles']}",
        f"Tasks: {overview['tasks']}",
        f"Notes: {overview['notes']}",
    ]
    return "\n".join(lines)


def _format_memory_delete_preview(pending: PendingMemoryDeletion) -> str:
    return "\n".join(
        [
            "Memory delete preview:",
            f"Type: {pending.memory_type}",
            f"ID: {pending.item_id}",
            f"Item: {pending.label}",
            "",
            "Run /memory delete-confirm to delete or /memory delete-cancel to cancel.",
        ]
    )


def _format_memory_sessions(sessions: tuple[dict[str, object], ...]) -> str:
    if not sessions:
        return "Recent sessions:\nNo sessions found."

    lines = ["Recent sessions:"]
    for index, session in enumerate(sessions, start=1):
        lines.append(
            (
                f"{index}. {session.get('session_id')} - {int(session.get('turn_count') or 0)} turns - "
                f"{session.get('first_turn') or 'n/a'} -> {session.get('last_turn') or 'n/a'}"
            )
        )
    return "\n".join(lines)


def _parse_sessions_limit(raw_value: str | None) -> int:
    return _parse_list_limit(raw_value, default=10)


def _parse_system_process_limit(raw_value: str | None) -> int:
    return _parse_list_limit(raw_value, default=10)


def _parse_project_recent_limit(raw_value: str | None) -> int:
    return _parse_list_limit(raw_value, default=10, maximum=50)


def _parse_list_limit(raw_value: str | None, *, default: int = 20, maximum: int | None = None) -> int:
    if raw_value is None:
        return default
    try:
        limit = int(raw_value)
    except (TypeError, ValueError):
        return default
    if limit <= 0:
        return default
    if maximum is not None and limit > maximum:
        return maximum
    return limit


def _format_tasks(tasks: tuple[LocalTask, ...]) -> str:
    if not tasks:
        return "No tasks found."

    lines = ["Tasks:"]
    for index, task in enumerate(tasks, start=1):
        lines.append(f"{index}. [{task.status}] {task.text}")
    return "\n".join(lines)


def _format_notes(notes: tuple[NoteEntry, ...]) -> str:
    if not notes:
        return "No notes found."

    lines = ["Notes:"]
    for index, note in enumerate(notes, start=1):
        lines.append(f"{index}. {note.text}")
    return "\n".join(lines)


def _format_task_analysis(analysis: TaskAnalysis) -> str:
    lines = ["Task analysis:", f"Open tasks: {analysis.total_open_tasks}", ""]
    lines.append("Duplicate tasks:")
    if analysis.duplicate_groups:
        for index, group in enumerate(analysis.duplicate_groups, start=1):
            lines.append(f"{index}. {group[0]}")
            for duplicate in group[1:]:
                lines.append(f"   - {duplicate}")
    else:
        lines.append("No duplicate tasks.")

    lines.append("")
    lines.append("Vague tasks:")
    if analysis.vague_tasks:
        for index, task in enumerate(analysis.vague_tasks, start=1):
            lines.append(f"{index}. {task}")
    else:
        lines.append("No vague tasks.")

    lines.append("")
    lines.append("Time-related tasks:")
    if analysis.time_related_tasks:
        for index, task in enumerate(analysis.time_related_tasks, start=1):
            lines.append(f"{index}. {task}")
    else:
        lines.append("No time-related tasks.")

    lines.append("")
    lines.append("Suggested focus:")
    lines.append(analysis.suggested_focus)
    lines.append("")
    lines.append("Possible blocker:")
    lines.append(analysis.possible_blocker)
    lines.append("")
    lines.append("Suggested plan:")
    for index, step in enumerate(analysis.suggested_plan, start=1):
        lines.append(f"{index}. {step}")
    return "\n".join(lines)


def _format_task_suggestion(analysis: TaskAnalysis) -> str:
    return "\n".join(
        [
            "Suggested next task:",
            analysis.suggested_focus,
            "",
            "Reason:",
            describe_suggestion_reason(analysis),
        ]
    )


def _format_cleanup_preview(groups: tuple[DuplicateCleanupGroup, ...]) -> str:
    if not groups:
        return "No duplicate tasks found."

    lines = ["Cleanup preview:"]
    for index, group in enumerate(groups, start=1):
        lines.append(f"Duplicate group {index}:")
        lines.append("Keep:")
        lines.append(f"- {group.keep_text}")
        lines.append("")
        lines.append("Remove:")
        for task in group.remove_texts:
            lines.append(f"- {task}")
        lines.append("")
    lines.append("Run /tasks cleanup-confirm to remove duplicates.")
    return "\n".join(lines)


def _format_system_status(status: SystemStatus) -> str:
    return "\n".join(
        [
            "System status:",
            f"OS: {status.os}",
            f"CPU usage: {int(round(status.cpu_percent))}%",
            f"Memory usage: {int(round(status.memory_percent))}%",
            f"Uptime: {_format_uptime(status.uptime)}",
        ]
    )


def _format_system_resources(resources: SystemResources) -> str:
    return "\n".join(
        [
            "System resources:",
            f"CPU: {int(round(resources.cpu_percent))}% ({resources.cpu_count} cores)",
            (
                f"Memory: {_format_bytes(resources.memory_used)} / {_format_bytes(resources.memory_total)} "
                f"({int(round(resources.memory_percent))}%)"
            ),
            (
                f"Disk: {_format_bytes(resources.disk_used)} / {_format_bytes(resources.disk_total)} "
                f"({int(round(resources.disk_percent))}%)"
            ),
        ]
    )


def _format_system_processes(processes: list[ProcessInfo]) -> str:
    if not processes:
        return "Top processes:\nNo process information available."

    lines = ["Top processes:"]
    for index, process in enumerate(processes, start=1):
        lines.append(
            f"{index}. {process.name} - CPU: {int(round(process.cpu_percent))}% - Memory: {int(round(process.memory_percent))}%"
        )
    return "\n".join(lines)


def _format_system_context(context: SystemContext) -> str:
    lines = ["System context:", "Active processes:"]
    if context.active_processes:
        for process_name in context.active_processes:
            lines.append(f"- {process_name}")
    else:
        lines.append("No process information available.")
    lines.extend(
        [
            "",
            "Top CPU process:",
            context.top_cpu_process or "unavailable",
            "",
            "Top memory process:",
            context.top_memory_process or "unavailable",
        ]
    )
    return "\n".join(lines)


def _format_file_list(location: str, items: list[FileItem]) -> str:
    if not items:
        return f"Files in {location}:\nNo visible items found."

    lines = [f"Files in {location}:"]
    for index, item in enumerate(items, start=1):
        if item.kind == "folder":
            lines.append(f"{index}. {item.name} - folder - modified {item.modified_at}")
        else:
            lines.append(
                f"{index}. {item.name} - file - {_format_file_size(item.size_bytes or 0)} - modified {item.modified_at}"
            )
    return "\n".join(lines)


def _format_file_inspection(inspection: FileInspection) -> str:
    lines = [
        f"Inspection for {inspection.location}:",
        f"Visible items: {inspection.visible_items}",
        f"Folders: {inspection.folder_count}",
        f"Files: {inspection.file_count}",
        f"Direct file size: {_format_bytes(inspection.direct_file_size_bytes)}",
        "",
        "Top extensions:",
    ]
    if inspection.top_extensions:
        for extension, count in inspection.top_extensions:
            lines.append(f"- {extension}: {count}")
    else:
        lines.append("No file extensions found.")

    lines.extend(["", "Newest items:"])
    if inspection.newest_items:
        for index, item in enumerate(inspection.newest_items, start=1):
            lines.append(f"{index}. {item.name}")
    else:
        lines.append("No visible items found.")

    lines.extend(["", "Largest files:"])
    if inspection.largest_files:
        for index, item in enumerate(inspection.largest_files, start=1):
            lines.append(f"{index}. {item.name} - {_format_file_size(item.size_bytes or 0)}")
    else:
        lines.append("No files found.")
    return "\n".join(lines)


def _format_recent_files(items: list[FileItem]) -> str:
    if not items:
        return "Recent files:\nNo recent files found."

    lines = ["Recent files:"]
    for index, item in enumerate(items, start=1):
        lines.append(f"{index}. {item.name} - {_format_file_size(item.size_bytes or 0)} - modified {item.modified_at}")
    return "\n".join(lines)


def _format_file_organization_plan(plan: FileOrganizationPlan) -> str:
    lines = [f"File organization plan for {plan.location}:", ""]
    if plan.observations == ["No visible files found."]:
        lines.extend(
            [
                "No visible files found.",
                "Suggested step:",
                plan.suggested_steps[0] if plan.suggested_steps else "Add or inspect another supported location.",
                "",
                "Execution:",
                "Disabled in this build. This is only a plan.",
            ]
        )
        return "\n".join(lines)

    lines.append("Observations:")
    for observation in plan.observations:
        lines.append(f"- {observation}")
    lines.extend(["", "Suggested groups:"])
    if plan.suggested_groups:
        for index, group in enumerate(plan.suggested_groups, start=1):
            lines.append(f"{index}. {group}")
    else:
        lines.append("No grouping suggestions available.")
    lines.extend(["", "Suggested safe steps:"])
    for index, step in enumerate(plan.suggested_steps, start=1):
        lines.append(f"{index}. {step}")
    lines.extend(["", "Execution:", "Disabled in this build. This is only a plan."])
    return "\n".join(lines)


def _format_file_operation_preview(preview: FileOperationPreview, *, has_pending_operation: bool) -> str:
    lines = [f"File operation preview for {preview.location}:", ""]
    if not preview.files_to_move:
        lines.extend(
            [
                "No files available for organization preview.",
                "",
                "Execution:",
                "Disabled in this build. This is preview only.",
                "",
                "No filesystem changes were made.",
            ]
        )
        return "\n".join(lines)

    lines.append("Folders to create:")
    for index, folder_name in enumerate(preview.folders_to_create, start=1):
        lines.append(f"{index}. {folder_name}")

    lines.extend(["", "Files to move:"])
    for index, move in enumerate(preview.files_to_move, start=1):
        lines.append(f"{index}. {move.source_name} -> {move.target_folder}/{move.target_name}")

    lines.extend(["", "Ignored:"])
    for item in preview.ignored:
        lines.append(f"- {item}")

    lines.extend(
        [
            "",
            "Execution:",
            "Disabled until confirmation.",
            "",
            "Run /files confirm to execute or /files cancel to cancel." if has_pending_operation else "No executable file moves were prepared.",
            "",
            "No filesystem changes were made.",
        ]
    )
    return "\n".join(lines)


def _format_file_operation_result(result) -> str:
    lines = [
        "File operation result:",
        f"Created folders: {result.created_folders}",
        f"Moved files: {result.moved_files}",
        f"Skipped files: {len(result.skipped)}",
    ]
    if result.skipped:
        lines.extend(["", "Skipped:"])
        for item in result.skipped:
            lines.append(f"- {item}")
    if result.moved_files == 0:
        lines.extend(["", "No files were moved."])
    return "\n".join(lines)


def _format_project_saved(workspace: ProjectWorkspace) -> str:
    return "\n".join(
        [
            "Project saved:",
            f"Name: {workspace.name}",
            f"Path: {workspace.path}",
            "Current: yes",
        ]
    )


def _format_current_project(workspace: ProjectWorkspace | None) -> str:
    if workspace is None:
        return "No current project selected."
    return "\n".join(
        [
            "Current project:",
            f"Name: {workspace.name}",
            f"Path: {workspace.path}",
        ]
    )


def _format_project_list(workspaces: tuple[ProjectWorkspace, ...]) -> str:
    if not workspaces:
        return "No projects saved."
    lines = ["Projects:"]
    for index, workspace in enumerate(workspaces, start=1):
        suffix = " - current" if workspace.is_current else ""
        lines.append(f"{index}. {workspace.name}{suffix}")
    return "\n".join(lines)


def _format_project_brief(brief: ProjectBrief) -> str:
    lines = [
        "Project brief:",
        f"Name: {brief.name}",
        f"Path: {brief.path}",
        "",
        f"Visible items: {brief.visible_items}",
        f"Folders: {brief.folder_count}",
        f"Files: {brief.file_count}",
        "",
        "Likely project type:",
        brief.likely_project_type,
        "",
        "Detected indicators:",
    ]
    if brief.detected_indicators:
        for indicator in brief.detected_indicators:
            lines.append(f"- {indicator}")
    else:
        lines.append("- none")
    lines.extend(["", "Suggested next safe actions:"])
    for index, action in enumerate(brief.suggested_actions, start=1):
        lines.append(f"{index}. {action}")
    lines.extend(["", "Execution:", "Disabled unless using explicit guarded commands."])
    return "\n".join(lines)


def _format_project_files(items: list[FileItem]) -> str:
    if not items:
        return "Project files:\nNo visible items found."
    lines = ["Project files:"]
    for index, item in enumerate(items, start=1):
        if item.kind == "folder":
            lines.append(f"{index}. {item.name} - folder - modified {item.modified_at}")
        else:
            lines.append(f"{index}. {item.name} - file - {_format_file_size(item.size_bytes or 0)} - modified {item.modified_at}")
    return "\n".join(lines)


def _format_project_recent_activity(summary: RecentProjectActivitySummary) -> str:
    if not summary.items:
        return "Recent project activity:\nNo visible recent items found."
    lines = [
        "Recent project activity:",
        f"Project: {summary.project_name}",
        f"Path: {summary.project_path}",
        "",
    ]
    for index, item in enumerate(summary.items, start=1):
        if item.type == "folder":
            lines.append(f"{index}. {item.relative_path} - folder - modified {item.modified_at}")
        else:
            suffix = f" - {item.extension}" if item.extension else ""
            lines.append(
                f"{index}. {item.relative_path} - file - {_format_file_size(item.size_bytes or 0)}{suffix} - modified {item.modified_at}"
            )
    return "\n".join(lines)


def _format_workflow_saved(workflow: WorkflowRecord) -> str:
    lines = [
        "Workflow saved:",
        f"ID: {workflow.workflow_id}",
        f"Name: {workflow.name}",
        f"Description: {workflow.description}",
        f"Steps: {len(workflow.steps)}",
    ]
    if workflow.associated_project_id:
        lines.append(f"Associated project: {workflow.associated_project_id}")
    return "\n".join(lines)


def _format_workflow_list(workflows: tuple[WorkflowRecord, ...]) -> str:
    if not workflows:
        return "No workflows saved."
    lines = ["Workflows:"]
    for index, workflow in enumerate(workflows, start=1):
        lines.append(f"{index}. {workflow.workflow_id} - {workflow.name}")
    return "\n".join(lines)


def _format_workflow_detail(workflow: WorkflowRecord) -> str:
    lines = [
        "Workflow:",
        f"ID: {workflow.workflow_id}",
        f"Name: {workflow.name}",
        f"Description: {workflow.description}",
    ]
    if workflow.associated_project_id:
        lines.append(f"Associated project: {workflow.associated_project_id}")
    if workflow.tags:
        lines.append(f"Tags: {', '.join(workflow.tags)}")
    lines.append("Steps:")
    for index, step in enumerate(workflow.steps, start=1):
        lines.append(f"{index}. [{step.type}] {step.description}")
    return "\n".join(lines)


def _format_workflow_preview(preview: WorkflowPreview) -> str:
    lines = ["Workflow preview:", f"Workflow: {preview.workflow_name}", ""]
    for index, step in enumerate(preview.steps, start=1):
        lines.extend(
            [
                f"{index}. {step.original_step_type}",
                f"Status: {step.status}",
            ]
        )
        if step.mapped_action:
            lines.append(f"Mapped action: {step.mapped_action}")
        if step.reason:
            lines.append(f"Reason: {step.reason}")
        lines.append("")
    lines.append("Run /workflow confirm to execute supported safe steps.")
    lines.append("Run /workflow cancel to discard this preview.")
    return "\n".join(lines)


def _format_workflow_execution_result(result: WorkflowExecutionResult) -> str:
    lines = [
        "Workflow execution result:",
        f"Execution ID: {result.execution_id}",
        f"Workflow ID: {result.workflow_id}",
        f"Status: {result.status}",
        "",
        "Step results:",
    ]
    for index, step in enumerate(result.step_results, start=1):
        lines.append(f"{index}. {step.step_type} - {step.status}")
        lines.append(f"Message: {step.message}")
    return "\n".join(lines)


def _format_workflow_template_list(templates: tuple[WorkflowTemplate, ...]) -> str:
    if not templates:
        return "No workflow templates available."
    lines = ["Workflow templates:"]
    for index, template in enumerate(templates, start=1):
        lines.append(f"{index}. {template.template_id} - {template.name}")
    return "\n".join(lines)


def _format_workflow_template_detail(template: WorkflowTemplate) -> str:
    lines = [
        "Workflow template:",
        f"ID: {template.template_id}",
        f"Name: {template.name}",
        f"Description: {template.description}",
        f"Category: {template.category}",
    ]
    if template.tags:
        lines.append(f"Tags: {', '.join(template.tags)}")
    lines.append("Steps:")
    for index, step in enumerate(template.steps, start=1):
        lines.append(f"{index}. [{step.type}] {step.description}")
    return "\n".join(lines)


def _format_session_profiles(profiles: tuple[SessionProfileRecord, ...]) -> str:
    if not profiles:
        return "No session profiles saved."
    lines = ["Session profiles:"]
    for index, profile in enumerate(profiles, start=1):
        lines.append(f"{index}. {profile.profile_id} - {profile.name}")
    return "\n".join(lines)


def _format_session_profile_suggestions(suggestions: tuple[SessionProfileSuggestion, ...]) -> str:
    if not suggestions:
        return "No session profile suggestions available."
    lines = ["Session profile suggestions:"]
    for index, suggestion in enumerate(suggestions, start=1):
        lines.append(f"{index}. {suggestion.suggestion_id} - {suggestion.name}")
    return "\n".join(lines)


def _format_session_profile_saved(profile: SessionProfileRecord) -> str:
    lines = [
        "Session profile saved:",
        f"ID: {profile.profile_id}",
        f"Name: {profile.name}",
        f"Description: {profile.description}",
        f"Apps: {len(profile.apps)}",
        f"Context items: {len(profile.context_items)}",
    ]
    if profile.associated_project_id:
        lines.append(f"Associated project: {profile.associated_project_id}")
    return "\n".join(lines)


def _format_session_profile_detail(profile: SessionProfileRecord) -> str:
    lines = [
        "Session profile:",
        f"ID: {profile.profile_id}",
        f"Name: {profile.name}",
        f"Description: {profile.description}",
    ]
    if profile.associated_project_id:
        lines.append(f"Associated project: {profile.associated_project_id}")
    if profile.tags:
        lines.append(f"Tags: {', '.join(profile.tags)}")
    lines.append("Apps:")
    for index, app in enumerate(profile.apps, start=1):
        lines.append(
            f"{index}. {app.app_alias} - {app.purpose} (Requires confirmation: {'yes' if app.requires_confirmation else 'no'})"
        )
    lines.append("Context items:")
    for index, item in enumerate(profile.context_items, start=1):
        lines.append(f"{index}. [{item.type}] {item.description}")
    return "\n".join(lines)


def _format_project_memory_saved(memory: ProjectMemoryRecord) -> str:
    lines = [
        "Project memory saved:",
        f"ID: {memory.project_memory_id}",
        f"Project ID: {memory.project_id}",
        f"Type: {memory.memory_type}",
        f"Title: {memory.title}",
        f"Content: {memory.content}",
    ]
    if memory.tags:
        lines.append(f"Tags: {', '.join(memory.tags)}")
    return "\n".join(lines)


def _format_project_memory_list(
    memories: tuple[ProjectMemoryRecord, ...],
    *,
    project: ProjectWorkspace,
    memory_type: str | None = None,
) -> str:
    if not memories:
        if memory_type is not None:
            return f"No project memories saved for type '{memory_type}' in project {project.name}."
        return f"No project memories saved for project {project.name}."
    lines = [f"Project memories for {project.name}:"]
    for index, memory in enumerate(memories, start=1):
        lines.append(f"{index}. {memory.project_memory_id} - [{memory.memory_type}] {memory.title}")
    return "\n".join(lines)


def _format_memory_review_project_memories(memories: tuple[ProjectMemoryRecord, ...]) -> str:
    if not memories:
        return "No project memories saved."
    lines = ["Project memories:"]
    for index, memory in enumerate(memories, start=1):
        lines.append(f"{index}. {memory.project_memory_id} - [{memory.memory_type}] {memory.title}")
    return "\n".join(lines)


def _format_project_memory_detail(memory: ProjectMemoryRecord) -> str:
    lines = [
        "Project memory:",
        f"ID: {memory.project_memory_id}",
        f"Project ID: {memory.project_id}",
        f"Type: {memory.memory_type}",
        f"Title: {memory.title}",
        f"Content: {memory.content}",
        f"Created at: {serialize_utc_timestamp(memory.created_at)}",
        f"Updated at: {serialize_utc_timestamp(memory.updated_at)}",
    ]
    if memory.tags:
        lines.append(f"Tags: {', '.join(memory.tags)}")
    return "\n".join(lines)


def _format_workflow_pattern_list(patterns: tuple[WorkflowPatternRecord, ...], *, project_only: bool) -> str:
    if not patterns:
        return "No workflow patterns recorded for the current project." if project_only else "No workflow patterns recorded."
    lines = ["Project workflow patterns:" if project_only else "Workflow patterns:"]
    for index, pattern in enumerate(patterns, start=1):
        lines.append(
            f"{index}. {pattern.pattern_id} - {pattern.workflow_name} "
            f"(uses: {pattern.usage_count}, success: {pattern.success_count}, "
            f"failure: {pattern.failure_count}, skipped: {pattern.skipped_step_count})"
        )
    return "\n".join(lines)


def _format_routine_saved(routine: RoutineRecord) -> str:
    lines = [
        "Routine saved:",
        f"ID: {routine.routine_id}",
        f"Name: {routine.name}",
        f"Description: {routine.description}",
        f"Steps: {len(routine.steps)}",
    ]
    if routine.tags:
        lines.append(f"Tags: {', '.join(routine.tags)}")
    return "\n".join(lines)


def _format_routine_list(routines: tuple[RoutineRecord, ...]) -> str:
    if not routines:
        return "No routines saved."
    lines = ["Routines:"]
    for index, routine in enumerate(routines, start=1):
        lines.append(f"{index}. {routine.routine_id} - {routine.name}")
    return "\n".join(lines)


def _format_routine_detail(routine: RoutineRecord) -> str:
    lines = [
        "Routine:",
        f"ID: {routine.routine_id}",
        f"Name: {routine.name}",
        f"Description: {routine.description}",
    ]
    if routine.tags:
        lines.append(f"Tags: {', '.join(routine.tags)}")
    lines.append("Steps:")
    for index, step in enumerate(routine.steps, start=1):
        lines.append(
            f"{index}. {step.command} - {step.description} "
            f"(Requires confirmation: {'yes' if step.requires_confirmation else 'no'})"
        )
    return "\n".join(lines)


def _format_preference_saved(preference: PreferenceRecord) -> str:
    lines = [
        "Preference saved:",
        f"ID: {preference.preference_id}",
        f"Category: {preference.category}",
        f"Key: {preference.key}",
        f"Value: {_format_preference_value(preference.value)}",
    ]
    if preference.description:
        lines.append(f"Description: {preference.description}")
    return "\n".join(lines)


def _format_preference_detail(preference: PreferenceRecord) -> str:
    lines = [
        "Preference:",
        f"ID: {preference.preference_id}",
        f"Category: {preference.category}",
        f"Key: {preference.key}",
        f"Value: {_format_preference_value(preference.value)}",
        f"Created at: {serialize_utc_timestamp(preference.created_at)}",
        f"Updated at: {serialize_utc_timestamp(preference.updated_at)}",
    ]
    if preference.description:
        lines.append(f"Description: {preference.description}")
    return "\n".join(lines)


def _format_preference_list(preferences: tuple[PreferenceRecord, ...], *, category: str | None = None) -> str:
    if not preferences:
        return (
            f"No preferences saved for category '{category}'."
            if category is not None
            else "No preferences saved."
        )
    lines = ["Preferences:"]
    for index, preference in enumerate(preferences, start=1):
        lines.append(
            f"{index}. {preference.preference_id} - [{preference.category}] {preference.key} = "
            f"{_format_preference_value(preference.value)}"
        )
    return "\n".join(lines)


def _format_preference_value(value: object) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True)


def _parse_preference_cli_value(raw_value: str) -> object:
    candidate = raw_value.strip()
    if not candidate:
        raise ValueError("Preference value is required.")
    if candidate[0] in {'{', '[', '"'} or candidate in {"true", "false", "null"}:
        return json.loads(candidate)
    return candidate


def _format_workspace_preparation_plan(plan: WorkspacePreparationPlan) -> str:
    lines = [
        "Workspace preparation plan:",
        f"Plan ID: {plan.plan_id}",
        f"Project: {plan.project_name}",
        f"Path: {plan.project_path}",
        f"Detected project type: {plan.detected_project_type}",
        "",
        "Recommended steps:",
    ]
    for index, step in enumerate(plan.recommended_steps, start=1):
        lines.append(
            f"{index}. [{step.type}] {step.description} "
            f"(Safe later: {'yes' if step.safe_to_execute_later else 'no'}, "
            f"Requires confirmation: {'yes' if step.requires_confirmation else 'no'}, "
            f"Source: {step.source})"
        )
    lines.extend(["", "Warnings:"])
    if plan.warnings:
        for warning in plan.warnings:
            lines.append(f"- {warning}")
    else:
        lines.append("- none")
    return "\n".join(lines)


def _format_action_plan(plan: ActionPlan) -> str:
    lines = ["Action plan:", "", "Request:", plan.request, "", "Observations:"]
    for observation in plan.observations:
        lines.append(f"- {observation}")
    lines.extend(["", "Possible causes:"])
    for cause in plan.possible_causes:
        lines.append(f"- {cause}")
    lines.extend(["", "Suggested steps:"])
    for index, step in enumerate(plan.steps, start=1):
        lines.append(f"{index}. {step}")
    lines.extend(
        [
            "",
            "Next action:",
            plan.next_action,
            "",
            "Execution:",
            "Disabled in this build.",
        ]
    )
    return "\n".join(lines)


def _format_execution_preview(proposal: PendingExecutionProposal, *, requested_target: str | None = None) -> str:
    display_target = requested_target or proposal.target
    lines = [
        "Execution preview:",
        f"Action: {'open application' if proposal.action_type == 'application.launch' else proposal.action_type}",
        f"Target: {display_target}",
    ]
    if display_target != proposal.target:
        lines.append(f"Resolved app: {proposal.target}")
    lines.extend(
        [
            f"Resolved command: {proposal.resolved_command}",
            f"Risk: {proposal.risk_level}",
            f"Requires confirmation: {'yes' if proposal.requires_confirmation else 'no'}",
            "",
            "Run /confirm to execute or /cancel to cancel.",
        ]
    )
    return "\n".join(lines)


def _format_execution_history(events: tuple[ExecutionAuditEvent, ...]) -> str:
    if not events:
        return "No execution audit events found."

    blocks = [_format_execution_event_block(event) for event in events]
    return "Execution history:\n" + "\n\n".join(blocks)


def _format_last_execution_event(event: ExecutionAuditEvent | None) -> str:
    if event is None:
        return "No execution audit events found."
    return "Latest execution event:\n" + _format_execution_event_block(event)


def _format_execution_event_block(event: ExecutionAuditEvent) -> str:
    confirmed = "pending" if event.confirmed is None else ("yes" if event.confirmed else "no")
    success = "pending" if event.success is None else ("yes" if event.success else "no")
    lines = [
        f"[{event.created_at}] {event.event_type}",
        f"Action: {event.action_type or 'n/a'}",
        f"Target: {event.target or 'n/a'}",
        f"Command: {event.resolved_command or 'n/a'}",
        f"Risk: {event.risk_level or 'n/a'}",
        f"Confirmed: {confirmed}",
        f"Success: {success}",
    ]
    if event.error:
        lines.append(f"Error: {event.error}")
    return "\n".join(lines)


def _format_uptime(seconds: float) -> str:
    total_seconds = max(int(seconds), 0)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, _ = divmod(remainder, 60)
    return f"{hours}h {minutes}m"


def _format_bytes(value: int) -> str:
    if value <= 0:
        return "0 GB"
    gigabytes = value / (1024**3)
    if gigabytes >= 10:
        return f"{gigabytes:.0f} GB"
    return f"{gigabytes:.1f} GB"


def _format_file_size(value: int) -> str:
    if value <= 0:
        return "0 B"
    if value < 1024:
        return f"{value} B"
    if value < 1024**2:
        return f"{value / 1024:.1f} KB"
    if value < 1024**3:
        return f"{value / (1024**2):.1f} MB"
    return _format_bytes(value)


def _is_safe_open_target(value: str) -> bool:
    normalized = " ".join(value.strip().lower().split())
    if not normalized:
        return False
    if not _SAFE_OPEN_PATTERN.fullmatch(normalized):
        return False
    if normalized in _BANNED_OPEN_INPUTS:
        return False
    return True


def _format_identity(identity: AssistantIdentity) -> str:
    fallback = "yes" if identity.fallback_used else "no"
    return "\n".join(
        [
            "Assistant identity:",
            f"Name: {identity.name}",
            f"Role: {identity.role}",
            f"Mode: {identity.mode}",
            f"Config: {identity.source_path}",
            f"Fallback used: {fallback}",
        ]
    )


def _format_runtime_status(status) -> str:
    return "\n".join(
        [
            "Runtime status:",
            f"Mode: {status.mode}",
            f"Assistant: {status.assistant_name}",
            f"Identity config: {status.identity_config_path}",
            f"Identity fallback used: {'yes' if status.identity_fallback_used else 'no'}",
            f"Safe intent boundary: {'enabled' if status.safe_intent_boundary_enabled else 'disabled'}",
            f"LM Studio reachable: {'yes' if status.lmstudio_reachable else 'no'}",
            f"LM Studio model: {status.lmstudio_model or 'unavailable'}",
            f"Provider base URL: {status.provider_base_url}",
            f"Memory DB: {status.memory_db_path}",
            f"Memory available: {'yes' if status.memory_available else 'no'}",
            f"Total turns: {status.total_turns if status.total_turns is not None else 'unavailable'}",
            f"Current session turns: {status.current_session_turns if status.current_session_turns is not None else 'unavailable'}",
            f"Context limit: {status.context_limit}",
        ]
    )


def _format_daily_brief(brief: DailyBrief) -> str:
    lines = ["Daily brief:", "Open tasks:"]
    if brief.open_tasks:
        for index, task in enumerate(brief.open_tasks, start=1):
            lines.append(f"{index}. {task.text}")
    else:
        lines.append("No open tasks.")

    lines.append("")
    lines.append("Recent notes:")
    if brief.recent_notes:
        for index, note in enumerate(brief.recent_notes, start=1):
            lines.append(f"{index}. {note.text}")
    else:
        lines.append("No recent notes.")

    lines.append("")
    lines.append("Recent context:")
    lines.append(summarize_recent_conversation_themes(brief.recent_conversation_turns))
    lines.append("")
    lines.append("Suggested focus:")
    lines.append(brief.suggested_focus)
    lines.append("")
    lines.append("Possible blocker:")
    lines.append(brief.possible_blocker)
    lines.append("")
    lines.append("Next action:")
    lines.append(brief.next_action)
    return "\n".join(lines)


def _format_suggestions(suggestions: tuple[SmartSuggestion, ...]) -> str:
    if not suggestions:
        return "Suggestions:\nNo suggestions available right now."
    lines = ["Suggestions:"]
    for index, suggestion in enumerate(suggestions, start=1):
        lines.append(f"{index}. [{suggestion.suggestion_type}] {suggestion.title}")
        lines.append(f"Reason: {suggestion.reason}")
        lines.append(f"Confidence: {suggestion.confidence}")
        if suggestion.recommended_command:
            lines.append(f"Recommended command: {suggestion.recommended_command}")
    return "\n".join(lines)


def _format_manual_check(result: ManualCheckResult) -> str:
    lines = [
        "Manual check:",
        f"ID: {result.check_id}",
        f"Type: {result.check_type}",
        f"Summary: {result.summary}",
        "",
        "Findings:",
    ]
    for index, finding in enumerate(result.findings, start=1):
        lines.append(f"{index}. {finding}")
    if result.suggested_commands:
        lines.extend(["", "Suggested commands:"])
        for command in result.suggested_commands:
            lines.append(command)
    return "\n".join(lines)


def _format_assistant_plan(plan: AssistantPlan) -> str:
    lines = [
        "Assistant plan:",
        f"ID: {plan.assistant_plan_id}",
        f"Request: {plan.original_request}",
        f"Goal: {plan.interpreted_goal}",
    ]
    if plan.current_project_id:
        lines.append(f"Current project ID: {plan.current_project_id}")
    lines.extend(["", "Recommended steps:"])
    for index, step in enumerate(plan.recommended_steps, start=1):
        lines.append(f"{index}. [{step.type}] {step.description}")
        if step.suggested_command:
            lines.append(f"Command: {step.suggested_command}")
        lines.append(f"Requires confirmation: {'yes' if step.requires_confirmation else 'no'}")
        lines.append(f"Source: {step.source}")
    if plan.warnings:
        lines.extend(["", "Warnings:"])
        for warning in plan.warnings:
            lines.append(f"- {warning}")
    return "\n".join(lines)


def _format_prompt_evaluation_result(
    record: PromptEvaluationRecord,
    *,
    plan: AssistantPlan | None,
    capability_plan: CapabilityPlan | None,
    policy_result: SensitiveActionPolicyResult | None,
    maintenance_plan: SystemMaintenancePlan | None,
    browser_plan: BrowserTaskPlan | None,
    research_plan: WebResearchPlan | None,
    provider_would_be_used: bool,
) -> str:
    lines = [
        "Prompt evaluation:",
        f"Eval ID: {record.eval_id}",
        f"Prompt: {record.prompt}",
        f"Router route: {record.router_route_type or 'none'}",
        f"Router confidence: {record.router_confidence or 'none'}",
        f"Provider would be used: {'yes' if provider_would_be_used else 'no'}",
    ]
    if record.router_command:
        lines.append(f"Router command: {record.router_command}")
    if plan is not None:
        lines.append(f"Assistant plan ID: {plan.assistant_plan_id}")
        lines.append(f"Assistant plan steps: {len(plan.recommended_steps)}")
    if capability_plan is not None:
        lines.append(f"Capability plan ID: {capability_plan.capability_plan_id}")
        lines.append(f"Capability steps: {len(capability_plan.capabilities)}")
    if policy_result is not None:
        lines.append(f"Policy sensitivity: {policy_result.sensitivity_level}")
        if policy_result.categories:
            lines.append(f"Policy categories: {', '.join(policy_result.categories)}")
    if maintenance_plan is not None:
        lines.append(f"Maintenance plan ID: {maintenance_plan.maintenance_plan_id}")
        lines.append(f"Maintenance type: {maintenance_plan.maintenance_type}")
    if browser_plan is not None:
        lines.append(f"Browser plan ID: {browser_plan.browser_plan_id}")
        lines.append(f"Browser target site: {browser_plan.target_site or 'generic browser'}")
        if browser_plan.contact_lookup_summary:
            lines.append(f"Contact summary: {browser_plan.contact_lookup_summary}")
    if research_plan is not None:
        lines.append(f"Research plan ID: {research_plan.research_plan_id}")
        lines.append(f"Research answer type: {research_plan.expected_answer_type}")
    lines.extend(["", "Response preview:", record.response_preview])
    return "\n".join(lines)


def _format_prompt_evaluation_list(records: tuple[PromptEvaluationRecord, ...]) -> str:
    if not records:
        return "No prompt evaluations saved."
    lines = ["Prompt evaluations:"]
    for index, record in enumerate(records, start=1):
        lines.append(f"{index}. {record.eval_id} | {record.prompt}")
        lines.append(f"Route: {record.router_route_type or 'none'} | Command: {record.router_command or 'none'}")
        lines.append(f"Failure type: {record.failure_type or 'unmarked'}")
    return "\n".join(lines)


def _format_prompt_evaluation_detail(record: PromptEvaluationRecord) -> str:
    lines = [
        "Prompt evaluation:",
        f"Eval ID: {record.eval_id}",
        f"Prompt: {record.prompt}",
        f"Created at: {serialize_utc_timestamp(record.created_at)}",
        f"Router route: {record.router_route_type or 'none'}",
        f"Router command: {record.router_command or 'none'}",
        f"Router confidence: {record.router_confidence or 'none'}",
        f"Assistant plan ID: {record.assistant_plan_id or 'none'}",
        f"Failure type: {record.failure_type or 'unmarked'}",
        f"Notes: {record.notes or 'none'}",
        "",
        "Response preview:",
        record.response_preview,
    ]
    return "\n".join(lines)


def _format_prompt_evaluation_marked(record: PromptEvaluationRecord) -> str:
    return (
        "Prompt evaluation updated:\n"
        f"Eval ID: {record.eval_id}\n"
        f"Failure type: {record.failure_type or 'unmarked'}\n"
        f"Notes: {record.notes or 'none'}"
    )


def _format_prompt_failure_analysis(analysis: PromptFailureAnalysis) -> str:
    lines = [
        "Prompt failure analysis:",
        f"Analysis ID: {analysis.analysis_id}",
        f"Total evaluations: {analysis.total_evaluations}",
        "Counts by failure type:",
    ]
    if analysis.counts_by_failure_type:
        for failure_type, count in sorted(analysis.counts_by_failure_type.items()):
            lines.append(f"{failure_type}: {count}")
    else:
        lines.append("No failures recorded.")
    lines.append("Top failure types:")
    if analysis.top_failure_types:
        for failure_type, count in analysis.top_failure_types:
            lines.append(f"{failure_type}: {count}")
    else:
        lines.append("None.")
    return "\n".join(lines)


def _format_prompt_failure_recent(analysis: PromptFailureAnalysis, *, limit: int) -> str:
    lines = [
        "Recent prompt failures:",
        f"Showing up to: {limit}",
    ]
    if not analysis.recent_failures:
        lines.append("No recent failures found.")
        return "\n".join(lines)
    for index, record in enumerate(analysis.recent_failures, start=1):
        lines.append(f"{index}. {record.eval_id} | {record.prompt}")
        lines.append(f"Failure type: {record.failure_type or 'unclassified'}")
    return "\n".join(lines)


def _format_prompt_failure_focus(analysis: PromptFailureAnalysis) -> str:
    lines = ["Prompt failure focus:"]
    if not analysis.recommended_focus_areas:
        lines.append("No focus areas. Recorded evaluations are either good or absent.")
        return "\n".join(lines)
    for index, focus in enumerate(analysis.recommended_focus_areas, start=1):
        lines.append(f"{index}. {focus}")
    return "\n".join(lines)


def _format_capability_plan(plan: CapabilityPlan) -> str:
    lines = [
        "Capability plan:",
        f"ID: {plan.capability_plan_id}",
        f"Request: {plan.original_request}",
        f"Goal: {plan.interpreted_goal}",
        f"Policy sensitivity: {plan.policy_result.sensitivity_level}",
        "",
        "Capabilities:",
    ]
    for index, capability in enumerate(plan.capabilities, start=1):
        lines.append(f"{index}. {capability.capability_id} | {capability.name}")
        lines.append(f"Available now: {'yes' if capability.available_now else 'no'}")
        lines.append(f"Risk: {capability.risk_level}")
        lines.append(f"Requires confirmation: {'yes' if capability.requires_confirmation else 'no'}")
        if capability.reason_if_unavailable:
            lines.append(f"Unavailable reason: {capability.reason_if_unavailable}")
    if plan.safe_next_commands:
        lines.extend(["", "Safe next commands:"])
        lines.extend(plan.safe_next_commands)
    if plan.warnings:
        lines.extend(["", "Warnings:"])
        for warning in plan.warnings:
            lines.append(f"- {warning}")
    return "\n".join(lines)


def _format_web_research_plan(plan: WebResearchPlan) -> str:
    lines = [
        "Web research plan:",
        f"ID: {plan.research_plan_id}",
        f"Request: {plan.original_request}",
        f"Question: {plan.interpreted_question}",
        f"Expected answer type: {plan.expected_answer_type}",
        "",
        "Suggested search queries:",
    ]
    for query in plan.search_queries:
        lines.append(query)
    lines.extend(["", "Source requirements:"])
    for requirement in plan.source_requirements:
        lines.append(requirement)
    lines.extend(["", "Safety notes:"])
    for note in plan.safety_notes:
        lines.append(note)
    return "\n".join(lines)


def _format_browser_task_plan(plan: BrowserTaskPlan) -> str:
    lines = [
        "Browser task plan:",
        f"ID: {plan.browser_plan_id}",
        f"Request: {plan.original_request}",
        f"Goal: {plan.interpreted_goal}",
        f"Target site: {plan.target_site or 'generic browser'}",
        f"Risk level: {plan.risk_level}",
        f"Policy sensitivity: {plan.policy_result.sensitivity_level}",
        "",
        "Steps:",
    ]
    for index, step in enumerate(plan.steps, start=1):
        lines.append(f"{index}. {step.action_type} | {step.description}")
        lines.append(f"Requires confirmation: {'yes' if step.requires_confirmation else 'no'}")
        lines.append(f"Sensitive: {'yes' if step.sensitive else 'no'}")
    if plan.required_user_inputs:
        lines.extend(["", "Required user inputs:"])
        lines.extend(plan.required_user_inputs)
    if plan.contact_lookup_summary:
        lines.extend(["", "Contact lookup:"])
        lines.append(plan.contact_lookup_summary)
    if plan.warnings:
        lines.extend(["", "Warnings:"])
        for warning in plan.warnings:
            lines.append(f"- {warning}")
    return "\n".join(lines)


def _format_system_maintenance_plan(plan: SystemMaintenancePlan) -> str:
    lines = [
        "System maintenance plan:",
        f"ID: {plan.maintenance_plan_id}",
        f"Request: {plan.original_request}",
        f"Goal: {plan.interpreted_goal}",
        f"Type: {plan.maintenance_type}",
        "",
        "Recommended checks:",
    ]
    lines.extend(plan.recommended_checks or ("None.",))
    lines.extend(["", "Recommended safe actions:"])
    lines.extend(plan.recommended_safe_actions or ("None.",))
    lines.extend(["", "Risky actions requiring preview:"])
    lines.extend(plan.risky_actions_requiring_preview or ("None.",))
    lines.extend(["", "Blocked actions:"])
    lines.extend(plan.blocked_actions or ("None.",))
    if plan.warnings:
        lines.extend(["", "Warnings:"])
        for warning in plan.warnings:
            lines.append(f"- {warning}")
    return "\n".join(lines)


def _format_contact_saved(contact: ContactMemoryRecord) -> str:
    return f"Contact saved: {contact.display_name}"


def _format_contact_list(contacts: tuple[ContactMemoryRecord, ...]) -> str:
    if not contacts:
        return "No contacts saved."
    lines = ["Contacts:"]
    for index, contact in enumerate(contacts, start=1):
        lines.append(f"{index}. {contact.display_name} [{contact.contact_id}]")
    return "\n".join(lines)


def _format_contact_detail(contact: ContactMemoryRecord) -> str:
    lines = [
        "Contact:",
        f"ID: {contact.contact_id}",
        f"Display name: {contact.display_name}",
        f"Aliases: {', '.join(contact.aliases) if contact.aliases else 'none'}",
        f"Preferred channel: {contact.preferred_channel or 'none'}",
        f"Channel hint: {contact.channel_hint or 'none'}",
        f"Notes: {contact.notes or 'none'}",
    ]
    return "\n".join(lines)


def _format_contact_find_results(query: str, contacts: tuple[ContactMemoryRecord, ...]) -> str:
    if not contacts:
        return f"No contacts found for: {query}"
    lines = [f"Contact matches for: {query}"]
    for contact in contacts:
        lines.append(f"- {contact.display_name} ({contact.preferred_channel or 'no preferred channel'})")
    return "\n".join(lines)


def _build_prompt_evaluation_preview(
    *,
    route: AssistantBehaviorRoute,
    plan: AssistantPlan | None,
    capability_plan: CapabilityPlan | None,
    policy_result: SensitiveActionPolicyResult | None,
    maintenance_plan: SystemMaintenancePlan | None,
    browser_plan: BrowserTaskPlan | None,
    research_plan: WebResearchPlan | None,
    provider_would_be_used: bool,
) -> str:
    lines = [
        f"Route type: {route.route_type}",
        f"Route confidence: {route.confidence}",
    ]
    if route.command:
        lines.append(f"Local command candidate: {route.command}")
    if plan is not None:
        lines.append(f"Assistant plan goal: {plan.interpreted_goal}")
        if plan.recommended_steps:
            first_step = plan.recommended_steps[0]
            lines.append(f"First suggested step: {first_step.description}")
            if first_step.suggested_command:
                lines.append(f"First suggested command: {first_step.suggested_command}")
    if capability_plan is not None:
        lines.append(f"Capability goal: {capability_plan.interpreted_goal}")
        if capability_plan.capabilities:
            first_capability = capability_plan.capabilities[0]
            lines.append(f"First capability: {first_capability.capability_id}")
            lines.append(f"First capability available: {'yes' if first_capability.available_now else 'no'}")
    if policy_result is not None:
        lines.append(f"Policy sensitivity: {policy_result.sensitivity_level}")
    if maintenance_plan is not None:
        lines.append(f"Maintenance type: {maintenance_plan.maintenance_type}")
        if maintenance_plan.recommended_checks:
            lines.append(f"First maintenance check: {maintenance_plan.recommended_checks[0]}")
    if browser_plan is not None:
        lines.append(f"Browser target site: {browser_plan.target_site or 'generic browser'}")
        if browser_plan.steps:
            lines.append(f"First browser step: {browser_plan.steps[0].action_type}")
        if browser_plan.contact_lookup_summary:
            lines.append(f"Contact summary: {browser_plan.contact_lookup_summary}")
    if research_plan is not None:
        lines.append(f"Research answer type: {research_plan.expected_answer_type}")
        if research_plan.search_queries:
            lines.append(f"First research query: {research_plan.search_queries[0]}")
    lines.append(f"Provider would be used in normal mode: {'yes' if provider_would_be_used else 'no'}")
    return "\n".join(lines)


def _format_sensitive_policy_result(result: SensitiveActionPolicyResult) -> str:
    lines = [
        "Sensitive action policy:",
        f"ID: {result.policy_result_id}",
        f"Request: {result.original_request}",
        f"Sensitivity level: {result.sensitivity_level}",
        f"Categories: {', '.join(result.categories) if result.categories else 'none'}",
        f"Requires confirmation: {'yes' if result.requires_confirmation else 'no'}",
        f"Requires user presence: {'yes' if result.requires_user_presence else 'no'}",
    ]
    if result.blocked_reason:
        lines.append(f"Blocked reason: {result.blocked_reason}")
    if result.safe_alternative:
        lines.append(f"Safe alternative: {result.safe_alternative}")
    return "\n".join(lines)


def _format_router_explain(text: str, route: AssistantBehaviorRoute) -> str:
    lines = [
        "Router explanation:",
        f"Input: {text}",
        f"Route type: {route.route_type}",
        f"Confidence: {route.confidence}",
        f"Reason: {route.reason}",
    ]
    if route.command:
        lines.append(f"Command: {route.command}")
    return "\n".join(lines)


def _format_recovery_explanation(explanation: RecoveryExplanation) -> str:
    lines = [
        explanation.explanation,
        f"Likely reason: {explanation.likely_reason}",
        "Safe next steps:",
    ]
    for index, step in enumerate(explanation.safe_next_steps, start=1):
        lines.append(f"{index}. {step}")
    if explanation.related_safe_commands:
        lines.append("Related safe commands:")
        for command in explanation.related_safe_commands:
            lines.append(command)
    return "\n".join(lines)
