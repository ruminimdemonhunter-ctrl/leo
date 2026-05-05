from __future__ import annotations

import logging
from dataclasses import replace
from typing import TYPE_CHECKING, Callable

from core.events.event_bus import Event, EventBus, EventHandler
from core.runtime.runtime_status import RuntimeStatus, RuntimeStatusService
from core.shared.assistant_identity import AssistantIdentity, AssistantIdentityLoader
from core.shared.enums import EventType, TaskStatus
from core.shared.models import Task
from execution.adapters.conversation_adapter import ConversationAdapter
from execution.core import ActionRequest, ExecutionManager, ExecutionResult
from intelligence.planning.plan_graph import PlanGraph
from intelligence.reasoning.assistant_behavior_router import AssistantBehaviorRouter
from intelligence.reasoning.assistant_plan_service import AssistantPlan, AssistantPlanService
from intelligence.reasoning.browser_task_planner import BrowserTaskPlan, BrowserTaskPlanner
from intelligence.reasoning.capability_planner import CapabilityPlan, CapabilityPlanner
from intelligence.reasoning.daily_brief import DailyBrief, DailyBriefService
from intelligence.reasoning.manual_check_service import ManualCheckResult, ManualCheckService
from intelligence.reasoning.prompt_failure_analysis_service import PromptFailureAnalysis, PromptFailureAnalysisService
from intelligence.reasoning.sensitive_action_policy import SensitiveActionPolicy, SensitiveActionPolicyResult
from intelligence.reasoning.smart_suggestion_engine import SmartSuggestion, SmartSuggestionEngine
from intelligence.reasoning.system_maintenance_planner import SystemMaintenancePlan, SystemMaintenancePlanner
from intelligence.reasoning.web_research_planner import WebResearchPlan, WebResearchPlanner
from intelligence.reasoning.reasoning_engine import ReasoningEngine
from intelligence.reasoning.reasoning_trace import ReasoningTrace
from intelligence.reasoning.task_reasoner import (
    DuplicateCleanupGroup,
    TaskAnalysis,
    TaskReasoner,
    get_task_reasoning_note_limit,
    get_task_reasoning_task_limit,
)
from memory.core import (
    ContactMemoryRecord,
    ConversationTurn,
    ExecutionAuditEvent,
    LocalTask,
    MemoryManager,
    NoteEntry,
    PreferenceRecord,
    PromptEvaluationRecord,
    ProjectWorkspace,
    ProjectMemoryRecord,
    SessionProfileRecord,
    SessionProfileSuggestion,
    RoutineRecord,
    WorkflowPatternRecord,
    WorkflowRecord,
    WorkflowTemplate,
)
from perception.system_monitor.state_snapshot import StateSnapshot
from perception.text.intent_models import ParsedRequest
from perception.text.intent_parser import IntentParser
from perception.vision import OCRProcessor, PerceptionFusionEngine, ScreenFrame, UIStateExtractor, VisualContext
from perception.voice import VoiceContext

if TYPE_CHECKING:
    from core.runtime import RuntimeManager, RuntimeState


class Orchestrator:
    """Coordinates event intake and dispatch without implementing domain behavior."""

    def __init__(
        self,
        event_bus: EventBus | None = None,
        logger: logging.Logger | None = None,
        intent_parser: IntentParser | None = None,
        execution_manager: ExecutionManager | None = None,
        memory_manager: MemoryManager | None = None,
        reasoning_engine: ReasoningEngine | None = None,
        assistant_identity: AssistantIdentity | None = None,
        runtime_status_service: RuntimeStatusService | None = None,
        daily_brief_service: DailyBriefService | None = None,
        task_reasoner: TaskReasoner | None = None,
        runtime_manager: "RuntimeManager | None" = None,
    ) -> None:
        self._event_bus = event_bus or EventBus()
        self._logger = logger or logging.getLogger(__name__)
        self._assistant_identity = assistant_identity or AssistantIdentityLoader().load()
        self._intent_parser = intent_parser or IntentParser(self._event_bus)
        self._memory_manager = memory_manager or MemoryManager(self._event_bus)
        self._execution_manager = execution_manager or ExecutionManager(
            self._event_bus,
            conversation_adapter=ConversationAdapter(
                assistant_identity=self._assistant_identity,
                history_reader=self._memory_manager,
            ),
        )
        self._runtime_status_service = runtime_status_service or RuntimeStatusService(
            assistant_identity=self._assistant_identity,
            memory_manager=self._memory_manager,
        )
        self._daily_brief_service = daily_brief_service or DailyBriefService(
            memory_manager=self._memory_manager,
        )
        self._smart_suggestion_engine = SmartSuggestionEngine(memory_manager=self._memory_manager)
        self._manual_check_service = ManualCheckService(
            memory_manager=self._memory_manager,
            suggestion_engine=self._smart_suggestion_engine,
        )
        self._sensitive_action_policy = SensitiveActionPolicy()
        self._assistant_plan_service = AssistantPlanService(
            memory_manager=self._memory_manager,
            suggestion_engine=self._smart_suggestion_engine,
            behavior_router=AssistantBehaviorRouter(),
        )
        self._browser_task_planner = BrowserTaskPlanner(policy=self._sensitive_action_policy, memory_manager=self._memory_manager)
        self._capability_planner = CapabilityPlanner(memory_manager=self._memory_manager, policy=self._sensitive_action_policy)
        self._system_maintenance_planner = SystemMaintenancePlanner(policy=self._sensitive_action_policy)
        self._web_research_planner = WebResearchPlanner()
        self._prompt_failure_analysis_service = PromptFailureAnalysisService()
        self._task_reasoner = task_reasoner or TaskReasoner()
        self._reasoning_engine = reasoning_engine or ReasoningEngine(
            self._event_bus,
            execution_manager=self._execution_manager,
        )
        self._runtime_manager = runtime_manager
        if self._runtime_manager is not None:
            self._runtime_manager.register_subsystem(
                "orchestrator",
                startup=self.async_start,
                shutdown=self.async_shutdown,
                metadata={"mode": "sync-compatible"},
            )
        self._ocr_processor = OCRProcessor()
        self._ui_extractor = UIStateExtractor()
        self._fusion_engine = PerceptionFusionEngine(self._event_bus)
        self._parsed_requests: list[ParsedRequest] = []
        self._plans: list[PlanGraph] = []
        self._reasoning_traces: list[ReasoningTrace] = []
        self._action_requests: list[ActionRequest] = []
        self._execution_results: list[ExecutionResult] = []
        self._latest_system_context: StateSnapshot | None = None
        self._latest_visual_context: VisualContext | None = None
        self._latest_voice_context: VoiceContext | None = None
        self._fused_perception_snapshots: list[dict[str, object]] = []
        self._event_bus.register(EventType.USER_REQUEST_RECEIVED.value, self._handle_user_request)
        self._event_bus.register(EventType.SYSTEM_CONTEXT_UPDATED.value, self._handle_context_snapshot)
        self._event_bus.register(EventType.TASK_CREATED.value, self._handle_task_lifecycle_event)
        self._event_bus.register(EventType.TASK_UPDATED.value, self._handle_task_lifecycle_event)
        self._event_bus.register(EventType.TASK_COMPLETED.value, self._handle_task_lifecycle_event)
        self._event_bus.register(EventType.TASK_FAILED.value, self._handle_task_lifecycle_event)
        self._event_bus.register(EventType.SCREEN_CAPTURED.value, self._handle_screen_captured)
        self._event_bus.register(EventType.OCR_COMPLETED.value, self._handle_ocr_completed)
        self._event_bus.register(EventType.UI_STATE_UPDATED.value, self._handle_ui_state_updated)
        self._event_bus.register(EventType.VOICE_SESSION_STARTED.value, self._handle_voice_session_started)
        self._event_bus.register(EventType.VOICE_TRANSCRIBED.value, self._handle_voice_transcribed)
        self._event_bus.register(EventType.PERCEPTION_FUSED.value, self._handle_perception_fused)

    def receive_event(self, event: Event) -> None:
        self._logger.debug(
            "Received event",
            extra={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "source": event.source,
                "priority": int(event.priority),
            },
        )
        self.dispatch_event(event)

    def register_handler(self, event_type: str, handler: EventHandler) -> None:
        self._logger.debug("Registering event handler", extra={"event_type": event_type})
        self._event_bus.register(event_type, handler)

    def register_global_handler(self, handler: Callable[[Event], None]) -> None:
        self._logger.debug("Registering global event handler")
        self._event_bus.register_global(handler)

    def dispatch_event(self, event: Event) -> None:
        self._logger.debug("Dispatching event", extra={"event_id": event.event_id})
        self._event_bus.dispatch(event)

    def get_parsed_requests(self) -> tuple[ParsedRequest, ...]:
        return tuple(self._parsed_requests)

    def get_latest_parsed_request(self) -> ParsedRequest | None:
        if not self._parsed_requests:
            return None
        return self._parsed_requests[-1]

    def get_action_requests(self) -> tuple[ActionRequest, ...]:
        return tuple(self._action_requests)

    def get_execution_results(self) -> tuple[ExecutionResult, ...]:
        return tuple(self._execution_results)

    def get_plans(self) -> tuple[PlanGraph, ...]:
        return tuple(self._plans)

    def get_reasoning_traces(self) -> tuple[ReasoningTrace, ...]:
        return tuple(self._reasoning_traces)

    def get_unified_perception_snapshots(self) -> tuple[dict[str, object], ...]:
        return tuple(self._fused_perception_snapshots)

    def get_assistant_identity(self) -> AssistantIdentity:
        return self._assistant_identity

    def get_runtime_status(self, session_id: str) -> RuntimeStatus:
        return self._runtime_status_service.collect(session_id)

    def get_daily_brief(self, session_id: str | None = None) -> DailyBrief:
        return self._daily_brief_service.generate(session_id)

    def generate_suggestions(self, *, project_inspector) -> tuple[SmartSuggestion, ...]:
        return self._smart_suggestion_engine.generate(project_inspector=project_inspector)

    def run_manual_check(self, check_type: str, *, project_inspector) -> ManualCheckResult:
        return self._manual_check_service.run_check(check_type, project_inspector=project_inspector)

    def create_assistant_plan(self, request: str, *, project_inspector) -> AssistantPlan:
        return self._assistant_plan_service.create_plan(request, project_inspector=project_inspector)

    def create_capability_plan(self, request: str) -> CapabilityPlan:
        return self._capability_planner.create_plan(request)

    def check_sensitive_action_policy(self, request: str) -> SensitiveActionPolicyResult:
        return self._sensitive_action_policy.check(request)

    def create_browser_task_plan(self, request: str) -> BrowserTaskPlan:
        return self._browser_task_planner.create_plan(request)

    def create_system_maintenance_plan(self, request: str) -> SystemMaintenancePlan:
        return self._system_maintenance_planner.create_plan(request)

    def create_web_research_plan(self, request: str) -> WebResearchPlan:
        return self._web_research_planner.create_plan(request)

    def analyze_tasks(self) -> TaskAnalysis:
        tasks = list(self.list_local_tasks(limit=get_task_reasoning_task_limit()))
        notes = list(self.list_notes(limit=get_task_reasoning_note_limit()))
        return self._task_reasoner.analyze(tasks, notes)

    def suggest_next_task(self) -> str:
        tasks = list(self.list_local_tasks(limit=get_task_reasoning_task_limit()))
        notes = list(self.list_notes(limit=get_task_reasoning_note_limit()))
        return self._task_reasoner.suggest_next_task(tasks, notes)

    def preview_task_cleanup(self) -> tuple[DuplicateCleanupGroup, ...]:
        tasks = list(self.list_local_tasks(limit=get_task_reasoning_task_limit()))
        return tuple(self._task_reasoner.cleanup_preview(tasks))

    def get_recent_conversation_turns(self, limit: int = 20) -> tuple[ConversationTurn, ...]:
        return tuple(self._memory_manager.get_recent_turns(limit=limit))

    def get_conversation_turns_by_session(self, session_id: str, limit: int = 20) -> tuple[ConversationTurn, ...]:
        return tuple(self._memory_manager.get_turns_by_session(session_id, limit=limit))

    def add_contact(
        self,
        display_name: str,
        aliases: list[str] | tuple[str, ...] | None = None,
        preferred_channel: str | None = None,
        channel_hint: str | None = None,
        notes: str | None = None,
    ) -> ContactMemoryRecord:
        return self._memory_manager.add_contact(display_name, aliases, preferred_channel, channel_hint, notes)

    def list_contacts(self) -> tuple[ContactMemoryRecord, ...]:
        return tuple(self._memory_manager.list_contacts())

    def get_contact(self, contact_id: str) -> ContactMemoryRecord | None:
        return self._memory_manager.get_contact(contact_id)

    def find_contact(self, query: str) -> tuple[ContactMemoryRecord, ...]:
        return tuple(self._memory_manager.find_contact(query))

    def delete_contact(self, contact_id: str) -> bool:
        return self._memory_manager.delete_contact(contact_id)

    def get_conversation_stats(self, current_session_id: str | None = None) -> dict[str, object]:
        return self._memory_manager.get_conversation_stats(current_session_id=current_session_id)

    def list_conversation_sessions(self, limit: int = 10) -> tuple[dict[str, object], ...]:
        return tuple(self._memory_manager.list_conversation_sessions(limit=limit))

    def clear_conversation_session(self, session_id: str) -> int:
        return self._memory_manager.clear_conversation_session(session_id)

    def add_local_task(self, text: str, *, session_id: str | None = None) -> LocalTask:
        return self._memory_manager.add_local_task(text, session_id=session_id)

    def list_local_tasks(self, limit: int = 20) -> tuple[LocalTask, ...]:
        return tuple(self._memory_manager.list_local_tasks(limit=limit))

    def complete_local_task(self, identifier: str, *, visible_limit: int = 20) -> LocalTask | None:
        return self._memory_manager.complete_local_task(identifier, visible_limit=visible_limit)

    def delete_local_tasks_by_ids(self, ids: list[str]) -> int:
        return self._memory_manager.delete_local_tasks_by_ids(ids)

    def add_note(self, text: str, *, session_id: str | None = None) -> NoteEntry:
        return self._memory_manager.add_note(text, session_id=session_id)

    def list_notes(self, limit: int = 20) -> tuple[NoteEntry, ...]:
        return tuple(self._memory_manager.list_notes(limit=limit))

    def set_preference(
        self,
        category: str,
        key: str,
        value: object,
        description: str | None = None,
    ) -> PreferenceRecord:
        return self._memory_manager.set_preference(category, key, value, description)

    def get_preference(self, category: str, key: str) -> PreferenceRecord | None:
        return self._memory_manager.get_preference(category, key)

    def list_preferences(self, category: str | None = None) -> tuple[PreferenceRecord, ...]:
        return tuple(self._memory_manager.list_preferences(category))

    def delete_preference(self, preference_id: str) -> bool:
        return self._memory_manager.delete_preference(preference_id)

    def record_prompt_evaluation(
        self,
        *,
        prompt: str,
        router_route_type: str | None = None,
        router_command: str | None = None,
        router_confidence: str | None = None,
        assistant_plan_id: str | None = None,
        response_preview: str,
        failure_type: str | None = None,
        notes: str | None = None,
    ) -> PromptEvaluationRecord:
        return self._memory_manager.record_prompt_evaluation(
            prompt=prompt,
            router_route_type=router_route_type,
            router_command=router_command,
            router_confidence=router_confidence,
            assistant_plan_id=assistant_plan_id,
            response_preview=response_preview,
            failure_type=failure_type,
            notes=notes,
        )

    def list_prompt_evaluations(self, limit: int = 20) -> tuple[PromptEvaluationRecord, ...]:
        return tuple(self._memory_manager.list_prompt_evaluations(limit))

    def get_prompt_evaluation(self, eval_id: str) -> PromptEvaluationRecord | None:
        return self._memory_manager.get_prompt_evaluation(eval_id)

    def update_prompt_evaluation(
        self,
        eval_id: str,
        *,
        failure_type: str | None = None,
        notes: str | None = None,
    ) -> PromptEvaluationRecord | None:
        return self._memory_manager.update_prompt_evaluation(
            eval_id,
            failure_type=failure_type,
            notes=notes,
        )

    def delete_prompt_evaluation(self, eval_id: str) -> bool:
        return self._memory_manager.delete_prompt_evaluation(eval_id)

    def analyze_prompt_failures(self, *, limit: int = 100, recent_limit: int = 5) -> PromptFailureAnalysis:
        records = self._memory_manager.list_prompt_evaluations(limit=limit)
        return self._prompt_failure_analysis_service.analyze(records, recent_limit=recent_limit)

    def save_project_workspace(self, name: str, path: str) -> ProjectWorkspace:
        return self._memory_manager.save_project_workspace(name, path)

    def add_project_memory(
        self,
        project_id: str,
        memory_type: str,
        title: str,
        content: str,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> ProjectMemoryRecord:
        return self._memory_manager.add_project_memory(project_id, memory_type, title, content, tags)

    def list_project_memories(self, project_id: str, memory_type: str | None = None) -> tuple[ProjectMemoryRecord, ...]:
        return tuple(self._memory_manager.list_project_memories(project_id, memory_type))

    def get_project_memory(self, project_memory_id: str) -> ProjectMemoryRecord | None:
        return self._memory_manager.get_project_memory(project_memory_id)

    def delete_project_memory(self, project_memory_id: str) -> bool:
        return self._memory_manager.delete_project_memory(project_memory_id)

    def get_current_project_workspace(self) -> ProjectWorkspace | None:
        return self._memory_manager.get_current_project_workspace()

    def list_project_workspaces(self) -> tuple[ProjectWorkspace, ...]:
        return tuple(self._memory_manager.list_project_workspaces())

    def select_project_workspace(self, name: str) -> ProjectWorkspace | None:
        return self._memory_manager.select_project_workspace(name)

    def create_routine(
        self,
        *,
        name: str,
        description: str,
        steps: list[dict[str, object]],
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> RoutineRecord:
        return self._memory_manager.create_routine(name=name, description=description, steps=steps, tags=tags)

    def list_routines(self) -> tuple[RoutineRecord, ...]:
        return tuple(self._memory_manager.list_routines())

    def get_routine(self, routine_id: str) -> RoutineRecord | None:
        return self._memory_manager.get_routine(routine_id)

    def delete_routine(self, routine_id: str) -> bool:
        return self._memory_manager.delete_routine(routine_id)

    def create_workflow(
        self,
        *,
        name: str,
        description: str,
        steps: list[dict[str, object]],
        project_id: str | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> WorkflowRecord:
        return self._memory_manager.create_workflow(
            name=name,
            description=description,
            steps=steps,
            project_id=project_id,
            tags=tags,
        )

    def list_workflows(self) -> tuple[WorkflowRecord, ...]:
        return tuple(self._memory_manager.list_workflows())

    def get_workflow(self, workflow_id: str) -> WorkflowRecord | None:
        return self._memory_manager.get_workflow(workflow_id)

    def delete_workflow(self, workflow_id: str) -> bool:
        return self._memory_manager.delete_workflow(workflow_id)

    def update_workflow(self, workflow_id: str, fields: dict[str, object]) -> WorkflowRecord | None:
        return self._memory_manager.update_workflow(workflow_id, fields)

    def record_workflow_result(
        self,
        workflow_id: str,
        workflow_name: str,
        project_id: str | None,
        status: str,
        skipped_count: int,
    ) -> WorkflowPatternRecord:
        return self._memory_manager.record_workflow_result(
            workflow_id,
            workflow_name,
            project_id,
            status,
            skipped_count,
        )

    def list_workflow_patterns(self, project_id: str | None = None) -> tuple[WorkflowPatternRecord, ...]:
        return tuple(self._memory_manager.list_workflow_patterns(project_id))

    def get_workflow_pattern(self, pattern_id: str) -> WorkflowPatternRecord | None:
        return self._memory_manager.get_workflow_pattern(pattern_id)

    def delete_workflow_pattern(self, pattern_id: str) -> bool:
        return self._memory_manager.delete_workflow_pattern(pattern_id)

    def list_workflow_templates(self) -> tuple[WorkflowTemplate, ...]:
        return tuple(self._memory_manager.list_workflow_templates())

    def get_workflow_template(self, template_id: str) -> WorkflowTemplate | None:
        return self._memory_manager.get_workflow_template(template_id)

    def create_workflow_from_template(
        self,
        template_id: str,
        *,
        name: str | None = None,
        project_id: str | None = None,
    ) -> WorkflowRecord:
        return self._memory_manager.create_workflow_from_template(
            template_id,
            name=name,
            project_id=project_id,
        )

    def create_session_profile(
        self,
        *,
        name: str,
        description: str,
        apps: list[dict[str, object]],
        context_items: list[dict[str, object]],
        project_id: str | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> SessionProfileRecord:
        return self._memory_manager.create_session_profile(
            name=name,
            description=description,
            apps=apps,
            context_items=context_items,
            project_id=project_id,
            tags=tags,
        )

    def list_session_profiles(self) -> tuple[SessionProfileRecord, ...]:
        return tuple(self._memory_manager.list_session_profiles())

    def get_session_profile(self, profile_id: str) -> SessionProfileRecord | None:
        return self._memory_manager.get_session_profile(profile_id)

    def delete_session_profile(self, profile_id: str) -> bool:
        return self._memory_manager.delete_session_profile(profile_id)

    def list_session_profile_suggestions(self) -> tuple[SessionProfileSuggestion, ...]:
        return tuple(self._memory_manager.list_session_profile_suggestions())

    def get_session_profile_suggestion(self, suggestion_id: str) -> SessionProfileSuggestion | None:
        return self._memory_manager.get_session_profile_suggestion(suggestion_id)

    def save_session_profile_suggestion(
        self,
        suggestion_id: str,
        *,
        name: str | None = None,
        project_id: str | None = None,
    ) -> SessionProfileRecord:
        return self._memory_manager.save_session_profile_suggestion(
            suggestion_id,
            name=name,
            project_id=project_id,
        )

    def record_execution_audit_event(self, event: ExecutionAuditEvent) -> None:
        self._memory_manager.record_execution_audit_event(event)

    def get_recent_execution_audit_events(self, limit: int = 20) -> tuple[ExecutionAuditEvent, ...]:
        return tuple(self._memory_manager.get_recent_execution_audit_events(limit=limit))

    def get_execution_audit_events_by_session(self, session_id: str, limit: int = 20) -> tuple[ExecutionAuditEvent, ...]:
        return tuple(self._memory_manager.get_execution_audit_events_by_session(session_id, limit=limit))

    def get_last_execution_audit_event(self) -> ExecutionAuditEvent | None:
        return self._memory_manager.get_last_execution_audit_event()

    def get_latest_unified_perception_snapshot(self) -> dict[str, object] | None:
        if not self._fused_perception_snapshots:
            return None
        return self._fused_perception_snapshots[-1]

    async def async_start(self) -> None:
        self._logger.debug("Async orchestrator startup hook completed")

    async def async_shutdown(self) -> None:
        self._logger.debug("Async orchestrator shutdown hook completed")

    def get_runtime_state(self) -> "RuntimeState | None":
        if self._runtime_manager is None:
            return None
        return self._runtime_manager.state

    def _handle_user_request(self, event: Event) -> None:
        raw_input = str(event.payload.get("request") or event.payload.get("raw_input") or "")
        parsed = self._intent_parser.parse(raw_input)
        self._parsed_requests.append(parsed)
        task = self._create_task_for_request(parsed)
        self.dispatch_event(
            Event.create(
                source="orchestrator",
                event_type=EventType.TASK_CREATED.value,
                payload={"task": task.to_dict()},
            )
        )
        self._memory_manager.persist_parsed_request(parsed, task_id=task.task_id)
        session_id = str(event.payload.get("session_id") or "default")
        interface_source = str(event.payload.get("interface_source") or event.source)
        goal = self._goal_for_reasoning(parsed, session_id=session_id, source=interface_source)

        plan, request_results, trace, actions = self._reasoning_engine.process_goal(
            plan_id=f"plan.{task.task_id}",
            goal=goal,
            source_task_id=task.task_id,
        )
        self._plans.append(plan)
        self._reasoning_traces.append(trace)
        self._action_requests.extend(actions)
        self._execution_results.extend(request_results)
        self._memory_manager.persist_reasoning_trace(trace, task_id=task.task_id)

        for result in request_results:
            self._memory_manager.persist_execution_result(result, task_id=task.task_id)

        self._persist_conversation_turn(
            parsed=parsed,
            actions=actions,
            results=request_results,
            session_id=session_id,
            source=interface_source,
        )

        final_status = (
            TaskStatus.COMPLETED
            if all(result.success for result in request_results or [True])
            else TaskStatus.FAILED
        )
        self.dispatch_event(
            Event.create(
                source="orchestrator",
                event_type=(
                    EventType.TASK_COMPLETED.value
                    if final_status == TaskStatus.COMPLETED
                    else EventType.TASK_FAILED.value
                ),
                payload={"task": replace(task, status=final_status).to_dict()},
            )
        )

    @staticmethod
    def _goal_for_reasoning(
        parsed: ParsedRequest,
        *,
        session_id: str | None = None,
        source: str | None = None,
    ) -> dict[str, object]:
        goal_type = str(parsed.goal.get("goal_type", ""))
        goal: dict[str, object] = dict(parsed.goal)
        if session_id:
            goal["session_id"] = session_id
        if source:
            goal["source"] = source
        goal["user_message"] = parsed.raw_input

        if goal_type in {"conversation.response", "conversational.general", "conversation", "chat", "question", "unknown.goal"}:
            goal["goal_type"] = "conversation.response"
            goal["target"] = parsed.raw_input
            goal["prompt"] = parsed.raw_input

        if goal_type == "application.launch.intent":
            goal["goal_type"] = "application.launch"
            for entity in parsed.intent.entities:
                if entity.entity_type == "application_name":
                    goal["target"] = entity.normalized_value or entity.value
                    break

        if goal_type == "file.search.context":
            for entity in parsed.intent.entities:
                if entity.entity_type == "file_reference":
                    goal["goal_type"] = "filesystem.read"
                    goal["target"] = entity.normalized_value or entity.value
                    break

        return goal

    @staticmethod
    def _create_task_for_request(parsed: ParsedRequest) -> Task:
        return Task.create(
            source="orchestrator",
            goal=str(parsed.goal.get("goal_type", "unknown.goal")),
            status=TaskStatus.READY,
            context={
                "request_id": parsed.request_id,
                "intent_type": parsed.intent.intent_type,
            },
            metadata={"confidence_level": parsed.confidence_level.value},
        )

    def _handle_context_snapshot(self, event: Event) -> None:
        snapshot_payload = event.payload.get("snapshot")
        if isinstance(snapshot_payload, dict):
            snapshot = StateSnapshot.from_dict(snapshot_payload)
            self._latest_system_context = snapshot
            self._memory_manager.persist_context_snapshot(snapshot)
            self._fuse_latest_contexts()

    def _handle_task_lifecycle_event(self, event: Event) -> None:
        payload_task = event.payload.get("task")
        if isinstance(payload_task, dict):
            task = Task.from_dict(payload_task)
        else:
            task = Task.create(
                source=event.source,
                goal=str(event.payload.get("goal", event.event_type)),
                status=_status_from_event_type(event.event_type),
            )
        self._memory_manager.persist_task(task)

    def _handle_screen_captured(self, event: Event) -> None:
        frame_payload = event.payload.get("frame")
        if not isinstance(frame_payload, dict):
            return

        frame = ScreenFrame.from_dict(frame_payload)
        self._memory_manager.persist_perception_context(
            memory_type="screen_frame",
            source="perception.screen_capture_manager",
            payload=frame.to_dict(),
            tags=("screen", "capture"),
        )

        ocr_result = self._ocr_processor.extract_text(
            frame.extracted_text or str(frame.metadata.get("text_hint", "")),
            confidence_hint=float(frame.metadata.get("ocr_confidence_hint", 0.75)),
        )
        frame_with_ocr = ScreenFrame.from_dict(
            {
                **frame.to_dict(),
                "extracted_text": str(ocr_result.get("normalized_text", "")),
                "metadata": {
                    **frame.metadata,
                    "ocr_confidence": float(ocr_result.get("confidence", 0.0)),
                },
            }
        )
        self.dispatch_event(
            Event.create(
                source="orchestrator",
                event_type=EventType.OCR_COMPLETED.value,
                payload={
                    "frame": frame_with_ocr.to_dict(),
                    "ocr": ocr_result,
                },
            )
        )

        visual = self._ui_extractor.extract(frame_with_ocr)
        self.dispatch_event(
            Event.create(
                source="orchestrator",
                event_type=EventType.UI_STATE_UPDATED.value,
                payload={"visual_context": visual.to_dict()},
            )
        )

    def _handle_ocr_completed(self, event: Event) -> None:
        frame_payload = event.payload.get("frame")
        if isinstance(frame_payload, dict):
            self._memory_manager.persist_perception_context(
                memory_type="ocr_result",
                source="perception.ocr_processor",
                payload={
                    "frame": frame_payload,
                    "ocr": dict(event.payload.get("ocr", {})) if isinstance(event.payload.get("ocr"), dict) else {},
                },
                tags=("screen", "ocr"),
            )

    def _handle_ui_state_updated(self, event: Event) -> None:
        context_payload = event.payload.get("visual_context")
        if not isinstance(context_payload, dict):
            return

        context = VisualContext.from_dict(context_payload)
        self._latest_visual_context = context
        self._memory_manager.persist_perception_context(
            memory_type="visual_context",
            source="perception.ui_state_extractor",
            payload=context.to_dict(),
            tags=("visual", "ui_state"),
        )
        self._fuse_latest_contexts()

    def _handle_voice_session_started(self, event: Event) -> None:
        self._memory_manager.persist_perception_context(
            memory_type="voice_session",
            source="perception.voice_input_manager",
            payload={"session_id": event.payload.get("session_id")},
            tags=("voice", "session"),
        )

    def _handle_voice_transcribed(self, event: Event) -> None:
        payload = event.payload.get("voice_context")
        if not isinstance(payload, dict):
            return

        context = VoiceContext.from_dict(payload)
        self._latest_voice_context = context
        self._memory_manager.persist_perception_context(
            memory_type="voice_context",
            source="perception.voice_input_manager",
            payload=context.to_dict(),
            tags=("voice", "transcript"),
        )
        self._fuse_latest_contexts()

    def _handle_perception_fused(self, event: Event) -> None:
        fused_payload = event.payload.get("fused_context")
        if not isinstance(fused_payload, dict):
            return
        self._fused_perception_snapshots.append(dict(fused_payload))
        self._memory_manager.persist_perception_context(
            memory_type="fused_perception_context",
            source="perception.fusion_engine",
            payload=dict(fused_payload),
            tags=("perception", "fused"),
        )

    def _fuse_latest_contexts(self) -> None:
        fused = self._fusion_engine.fuse(
            visual_context=self._latest_visual_context,
            voice_context=self._latest_voice_context,
            system_context=self._latest_system_context,
            semantic_context={},
        )
        if not isinstance(fused, dict):
            return

    def _persist_conversation_turn(
        self,
        *,
        parsed: ParsedRequest,
        actions: tuple[ActionRequest, ...],
        results: tuple[ExecutionResult, ...],
        session_id: str,
        source: str,
    ) -> None:
        latest_result: ExecutionResult | None = None
        for action, result in zip(actions, results):
            if action.action_type in {"conversation.respond", "system.action_refused"}:
                latest_result = result

        if latest_result is None:
            return

        output = latest_result.output if isinstance(latest_result.output, dict) else {}
        turn = ConversationTurn.create(
            session_id=session_id,
            user_message=parsed.raw_input,
            assistant_response=(
                str(output["response"])
                if latest_result.success and isinstance(output.get("response"), str)
                else None
            ),
            source=source,
            provider=_string_or_none(output.get("provider")) or _string_or_none(latest_result.metadata.get("provider")),
            model=_string_or_none(output.get("model")) or _string_or_none(latest_result.metadata.get("model")),
            success=latest_result.success,
            error=latest_result.error,
            created_at=latest_result.timestamp,
        )
        self._memory_manager.persist_conversation_turn(turn)


def _status_from_event_type(event_type: str) -> TaskStatus:
    status_by_event = {
        EventType.TASK_CREATED.value: TaskStatus.PENDING,
        EventType.TASK_UPDATED.value: TaskStatus.RUNNING,
        EventType.TASK_COMPLETED.value: TaskStatus.COMPLETED,
        EventType.TASK_FAILED.value: TaskStatus.FAILED,
    }
    return status_by_event.get(event_type, TaskStatus.PENDING)


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
