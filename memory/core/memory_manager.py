from __future__ import annotations

import logging
import os
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from core.events import Event, EventBus
from core.shared.enums import EventType, TaskStatus
from core.shared.models import Task
from execution.core import ExecutionResult
from memory.core.contact_memory import ContactMemory, ContactMemoryRecord
from memory.core.conversation_memory import ConversationMemory, ConversationTurn
from memory.core.execution_audit_memory import ExecutionAuditEvent, ExecutionAuditMemory
from intelligence.reasoning.reasoning_trace import ReasoningTrace
from memory.core.episodic_memory import EpisodicMemory
from memory.core.memory_indexer import MemoryIndexer
from memory.core.memory_record import MemoryRecord
from memory.core.note_memory import NoteEntry, NoteMemory
from memory.core.preference_memory import PreferenceMemory, PreferenceRecord
from memory.core.prompt_evaluation_memory import PromptEvaluationMemory, PromptEvaluationRecord
from memory.core.project_memory import ProjectMemory, ProjectWorkspace
from memory.core.project_memory_records import ProjectMemoryRecord, ProjectScopedMemory
from memory.core.routine_memory import RoutineMemory, RoutineRecord
from memory.core.session_profile_memory import SessionProfileMemory, SessionProfileRecord
from memory.core.session_profile_suggestions import SessionProfileSuggestion, SessionProfileSuggestionService
from memory.core.semantic_memory import SemanticMemory
from memory.core.task_memory import LocalTask, TaskMemory
from memory.core.working_memory import WorkingMemory
from memory.core.workflow_memory import WorkflowMemory, WorkflowRecord
from memory.core.workflow_pattern_memory import WorkflowPatternMemory, WorkflowPatternRecord
from memory.core.workflow_templates import WorkflowTemplate, WorkflowTemplateService
from memory.repositories import (
    ConversationRepository,
    ContactRepository,
    ContextSnapshotRepository,
    ExecutionAuditRepository,
    ExecutionRepository,
    LocalTaskRepository,
    NoteRepository,
    ParsedRequestRepository,
    PreferenceRepository,
    PromptEvaluationRepository,
    ProjectMemoryRepository,
    ProjectRepository,
    RoutineRepository,
    SessionProfileRepository,
    TaskRepository,
    WorkflowPatternRepository,
    WorkflowRepository,
)
from perception.system_monitor.state_snapshot import StateSnapshot
from perception.text.intent_models import ParsedRequest

if TYPE_CHECKING:
    from intelligence.planning.plan_checkpoint import PlanCheckpoint
    from intelligence.planning.plan_graph import PlanGraph


class MemoryManager:
    """Routes memory operations across working, episodic, semantic, and repository tiers."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        sqlite_path: str | Path | None = None,
        working_memory: WorkingMemory | None = None,
        episodic_memory: EpisodicMemory | None = None,
        workflow_memory: WorkflowMemory | None = None,
        semantic_memory: SemanticMemory | None = None,
        memory_indexer: MemoryIndexer | None = None,
        task_repository: TaskRepository | None = None,
        local_task_repository: LocalTaskRepository | None = None,
        execution_audit_repository: ExecutionAuditRepository | None = None,
        execution_repository: ExecutionRepository | None = None,
        note_repository: NoteRepository | None = None,
        parsed_request_repository: ParsedRequestRepository | None = None,
        preference_repository: PreferenceRepository | None = None,
        prompt_evaluation_repository: PromptEvaluationRepository | None = None,
        project_memory_repository: ProjectMemoryRepository | None = None,
        project_repository: ProjectRepository | None = None,
        routine_repository: RoutineRepository | None = None,
        session_profile_repository: SessionProfileRepository | None = None,
        workflow_repository: WorkflowRepository | None = None,
        workflow_pattern_repository: WorkflowPatternRepository | None = None,
        context_snapshot_repository: ContextSnapshotRepository | None = None,
        conversation_repository: ConversationRepository | None = None,
        contact_repository: ContactRepository | None = None,
    ) -> None:
        self._event_bus = event_bus
        self._logger = logging.getLogger(__name__)
        database_path = Path(sqlite_path or os.getenv("LEO_MEMORY_DB_PATH", "data/leo_memory.sqlite3"))

        self.working_memory = working_memory or WorkingMemory()
        self.episodic_memory = episodic_memory or EpisodicMemory(database_path)
        self.workflow_repository = workflow_repository or WorkflowRepository(database_path)
        self.workflow_memory = workflow_memory or WorkflowMemory(self.workflow_repository)
        self.workflow_template_service = WorkflowTemplateService(self.workflow_memory)
        self.session_profile_repository = session_profile_repository or SessionProfileRepository(database_path)
        self.session_profile_memory = SessionProfileMemory(self.session_profile_repository)
        self.session_profile_suggestion_service = SessionProfileSuggestionService(self.session_profile_memory)
        self.semantic_memory = semantic_memory or SemanticMemory()
        self.memory_indexer = memory_indexer or MemoryIndexer()

        self.task_repository = task_repository or TaskRepository(database_path)
        self.local_task_repository = local_task_repository or LocalTaskRepository(database_path)
        self.execution_audit_repository = execution_audit_repository or ExecutionAuditRepository(database_path)
        self.execution_repository = execution_repository or ExecutionRepository(database_path)
        self.note_repository = note_repository or NoteRepository(database_path)
        self.parsed_request_repository = parsed_request_repository or ParsedRequestRepository(database_path)
        self.preference_repository = preference_repository or PreferenceRepository(database_path)
        self.prompt_evaluation_repository = prompt_evaluation_repository or PromptEvaluationRepository(database_path)
        self.project_memory_repository = project_memory_repository or ProjectMemoryRepository(database_path)
        self.project_repository = project_repository or ProjectRepository(database_path)
        self.routine_repository = routine_repository or RoutineRepository(database_path)
        self.workflow_pattern_repository = workflow_pattern_repository or WorkflowPatternRepository(database_path)
        self.context_snapshot_repository = context_snapshot_repository or ContextSnapshotRepository(database_path)
        self.conversation_repository = conversation_repository or ConversationRepository(database_path)
        self.contact_repository = contact_repository or ContactRepository(database_path)
        self.conversation_memory = ConversationMemory(self.conversation_repository)
        self.contact_memory = ContactMemory(self.contact_repository)
        self.execution_audit_memory = ExecutionAuditMemory(self.execution_audit_repository)
        self.task_memory = TaskMemory(self.local_task_repository)
        self.note_memory = NoteMemory(self.note_repository)
        self.preference_memory = PreferenceMemory(self.preference_repository)
        self.prompt_evaluation_memory = PromptEvaluationMemory(self.prompt_evaluation_repository)
        self.project_memory = ProjectMemory(self.project_repository)
        self.project_scoped_memory = ProjectScopedMemory(self.project_memory_repository, self.project_repository)
        self.routine_memory = RoutineMemory(self.routine_repository)
        self.workflow_pattern_memory = WorkflowPatternMemory(self.workflow_pattern_repository)

    def persist_parsed_request(self, parsed_request: ParsedRequest, *, task_id: str | None = None) -> None:
        self.parsed_request_repository.persist(parsed_request)
        record = MemoryRecord.create(
            memory_type="parsed_request",
            source="orchestrator",
            payload=parsed_request.to_dict(),
            tags=("parsed_request", parsed_request.intent.intent_type),
            metadata={"task_id": task_id or parsed_request.request_id},
        )
        self._record(record)

    def persist_execution_result(self, result: ExecutionResult, *, task_id: str | None = None) -> None:
        self.execution_repository.persist(result)
        record = MemoryRecord.create(
            memory_type="execution_result",
            source="execution.manager",
            payload=result.to_dict(),
            tags=("execution", result.verification_status.value),
            metadata={"task_id": task_id} if task_id else {},
        )
        self._record(record)
        self._dispatch(EventType.EXECUTION_PERSISTED.value, {"execution": result.to_dict()})

    def persist_context_snapshot(self, snapshot: StateSnapshot) -> None:
        self.context_snapshot_repository.persist(snapshot)
        self.working_memory.add_context_snapshot(snapshot)
        record = MemoryRecord.create(
            memory_type="context_snapshot",
            source="perception.context_manager",
            payload=snapshot.to_dict(),
            tags=("context_snapshot",),
        )
        self._record(record)
        self._dispatch(EventType.CONTEXT_SNAPSHOT_PERSISTED.value, {"snapshot": snapshot.to_dict()})

    def persist_task(self, task: Task) -> None:
        self.task_repository.persist(task)

        if task.status in {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED}:
            self.working_memory.clear_active_task(task.task_id)
        else:
            self.working_memory.set_active_task(task)

        record = MemoryRecord.create(
            memory_type="task",
            source="orchestrator",
            payload=task.to_dict(),
            tags=("task", task.status.value),
            metadata={"task_id": task.task_id},
        )
        self._record(record)
        self._dispatch(EventType.TASK_PERSISTED.value, {"task": task.to_dict()})

    def persist_reasoning_trace(self, trace: ReasoningTrace, *, task_id: str | None = None) -> None:
        record = MemoryRecord.create(
            memory_type="reasoning_trace",
            source="reasoning.engine",
            payload=trace.to_dict(),
            tags=("reasoning_trace",),
            metadata={"task_id": task_id} if task_id else {},
        )
        self._record(record)

    def persist_durable_plan(self, plan: "PlanGraph", *, task_id: str | None = None) -> None:
        record = MemoryRecord.create(
            memory_type="durable_plan",
            source="planner",
            payload=plan.to_dict(),
            tags=("durable_plan", plan.goal_type),
            metadata={"task_id": task_id, "plan_id": plan.plan_id} if task_id else {"plan_id": plan.plan_id},
        )
        self._record(record)

    def persist_plan_checkpoint(self, checkpoint: "PlanCheckpoint", *, task_id: str | None = None) -> None:
        record = MemoryRecord.create(
            memory_type="plan_checkpoint",
            source="execution.coordinator",
            payload=checkpoint.to_dict(),
            tags=("plan_checkpoint",),
            metadata=(
                {"task_id": task_id, "plan_id": checkpoint.plan_id, "checkpoint_id": checkpoint.checkpoint_id}
                if task_id
                else {"plan_id": checkpoint.plan_id, "checkpoint_id": checkpoint.checkpoint_id}
            ),
        )
        self._record(record)

    def persist_perception_context(
        self,
        *,
        memory_type: str,
        source: str,
        payload: dict[str, object],
        tags: tuple[str, ...] = (),
        task_id: str | None = None,
    ) -> None:
        record = MemoryRecord.create(
            memory_type=memory_type,
            source=source,
            payload=payload,
            tags=tags,
            metadata={"task_id": task_id} if task_id else {},
        )
        self._record(record)

    def update_task_status(self, task_id: str, status: TaskStatus) -> Task | None:
        existing = self.task_repository.get(task_id)
        if existing is None:
            return None
        updated = replace(existing, status=status)
        self.persist_task(updated)
        return updated

    def register_workflow(self, *, workflow_id: str, name: str, steps: tuple[str, ...], tags: tuple[str, ...] = ()) -> None:
        self.workflow_memory.register_workflow(workflow_id=workflow_id, name=name, steps=steps, tags=tags)

    def workflow_stats(self, workflow_id: str) -> dict[str, object] | None:
        workflow = self.workflow_memory.get_workflow(workflow_id)
        if workflow is None:
            return None
        return workflow.to_dict()

    def create_workflow(
        self,
        *,
        name: str,
        description: str,
        steps: list[dict[str, object]],
        project_id: str | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> WorkflowRecord:
        return self.workflow_memory.create_workflow(
            name=name,
            description=description,
            steps=steps,
            associated_project_id=project_id,
            tags=tags,
        )

    def list_workflows(self) -> list[WorkflowRecord]:
        return list(self.workflow_memory.list_workflows())

    def get_workflow(self, workflow_id: str) -> WorkflowRecord | None:
        return self.workflow_memory.get_workflow(workflow_id)

    def delete_workflow(self, workflow_id: str) -> bool:
        return self.workflow_memory.delete_workflow(workflow_id)

    def update_workflow(self, workflow_id: str, fields: dict[str, object]) -> WorkflowRecord | None:
        return self.workflow_memory.update_workflow(workflow_id, fields)

    def record_workflow_result(
        self,
        workflow_id: str,
        workflow_name: str,
        project_id: str | None,
        status: str,
        skipped_count: int,
    ) -> WorkflowPatternRecord:
        return self.workflow_pattern_memory.record_workflow_result(
            workflow_id,
            workflow_name,
            project_id,
            status,
            skipped_count,
        )

    def list_workflow_patterns(self, project_id: str | None = None) -> list[WorkflowPatternRecord]:
        return list(self.workflow_pattern_memory.list_workflow_patterns(project_id))

    def get_workflow_pattern(self, pattern_id: str) -> WorkflowPatternRecord | None:
        return self.workflow_pattern_memory.get_workflow_pattern(pattern_id)

    def delete_workflow_pattern(self, pattern_id: str) -> bool:
        return self.workflow_pattern_memory.delete_workflow_pattern(pattern_id)

    def list_workflow_templates(self) -> list[WorkflowTemplate]:
        return list(self.workflow_template_service.list_templates())

    def get_workflow_template(self, template_id: str) -> WorkflowTemplate | None:
        return self.workflow_template_service.get_template(template_id)

    def create_workflow_from_template(
        self,
        template_id: str,
        *,
        name: str | None = None,
        project_id: str | None = None,
    ) -> WorkflowRecord:
        return self.workflow_template_service.create_workflow_from_template(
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
        return self.session_profile_memory.create_profile(
            name=name,
            description=description,
            apps=apps,
            context_items=context_items,
            associated_project_id=project_id,
            tags=tags,
        )

    def list_session_profiles(self) -> list[SessionProfileRecord]:
        return list(self.session_profile_memory.list_profiles())

    def get_session_profile(self, profile_id: str) -> SessionProfileRecord | None:
        return self.session_profile_memory.get_profile(profile_id)

    def delete_session_profile(self, profile_id: str) -> bool:
        return self.session_profile_memory.delete_profile(profile_id)

    def list_session_profile_suggestions(self) -> list[SessionProfileSuggestion]:
        return list(self.session_profile_suggestion_service.list_suggestions())

    def get_session_profile_suggestion(self, suggestion_id: str) -> SessionProfileSuggestion | None:
        return self.session_profile_suggestion_service.get_suggestion(suggestion_id)

    def save_session_profile_suggestion(
        self,
        suggestion_id: str,
        *,
        name: str | None = None,
        project_id: str | None = None,
    ) -> SessionProfileRecord:
        return self.session_profile_suggestion_service.save_suggestion(
            suggestion_id,
            name=name,
            project_id=project_id,
        )

    def recent_memory_records(self, limit: int = 20) -> tuple[MemoryRecord, ...]:
        return self.episodic_memory.query_recent_history(limit)

    def persist_conversation_turn(self, turn: ConversationTurn) -> None:
        try:
            self.conversation_memory.persist_turn(turn)
        except Exception as error:  # pragma: no cover - defensive path
            self._logger.warning("Failed to persist conversation turn: %s", error)

    def get_recent_turns(self, limit: int = 20) -> list[ConversationTurn]:
        return self.conversation_memory.get_recent_turns(limit=limit)

    def get_turns_by_session(self, session_id: str, limit: int = 20) -> list[ConversationTurn]:
        return self.conversation_memory.get_turns_by_session(session_id, limit=limit)

    def get_conversation_stats(self, current_session_id: str | None = None) -> dict[str, object]:
        return self.conversation_memory.get_stats(current_session_id=current_session_id)

    def list_conversation_sessions(self, limit: int = 10) -> list[dict[str, object]]:
        return self.conversation_memory.list_sessions(limit=limit)

    def clear_conversation_session(self, session_id: str) -> int:
        return self.conversation_memory.clear_session(session_id)

    def add_contact(
        self,
        display_name: str,
        aliases: list[str] | tuple[str, ...] | None = None,
        preferred_channel: str | None = None,
        channel_hint: str | None = None,
        notes: str | None = None,
    ) -> ContactMemoryRecord:
        return self.contact_memory.add_contact(display_name, aliases, preferred_channel, channel_hint, notes)

    def list_contacts(self) -> list[ContactMemoryRecord]:
        return list(self.contact_memory.list_contacts())

    def get_contact(self, contact_id: str) -> ContactMemoryRecord | None:
        return self.contact_memory.get_contact(contact_id)

    def find_contact(self, query: str) -> list[ContactMemoryRecord]:
        return list(self.contact_memory.find_contact(query))

    def delete_contact(self, contact_id: str) -> bool:
        return self.contact_memory.delete_contact(contact_id)

    @property
    def conversation_database_path(self) -> str:
        return self.conversation_memory.db_path

    def add_local_task(self, text: str, *, session_id: str | None = None) -> LocalTask:
        return self.task_memory.add_task(text, session_id=session_id)

    def list_local_tasks(self, limit: int = 20) -> list[LocalTask]:
        return self.task_memory.list_tasks(limit=limit)

    def complete_local_task(self, identifier: str, *, visible_limit: int = 20) -> LocalTask | None:
        return self.task_memory.complete_task(identifier, visible_limit=visible_limit)

    def count_open_local_tasks(self) -> int:
        return self.task_memory.count_open_tasks()

    def delete_local_tasks_by_ids(self, ids: list[str]) -> int:
        return self.task_memory.delete_tasks_by_ids(ids)

    def add_note(self, text: str, *, session_id: str | None = None) -> NoteEntry:
        return self.note_memory.add_note(text, session_id=session_id)

    def list_notes(self, limit: int = 20) -> list[NoteEntry]:
        return self.note_memory.list_notes(limit=limit)

    def count_notes(self) -> int:
        return self.note_memory.count_notes()

    def set_preference(
        self,
        category: str,
        key: str,
        value: object,
        description: str | None = None,
    ) -> PreferenceRecord:
        return self.preference_memory.set_preference(category, key, value, description)

    def get_preference(self, category: str, key: str) -> PreferenceRecord | None:
        return self.preference_memory.get_preference(category, key)

    def list_preferences(self, category: str | None = None) -> list[PreferenceRecord]:
        return list(self.preference_memory.list_preferences(category))

    def delete_preference(self, preference_id: str) -> bool:
        return self.preference_memory.delete_preference(preference_id)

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
        return self.prompt_evaluation_memory.record_prompt_evaluation(
            prompt=prompt,
            router_route_type=router_route_type,
            router_command=router_command,
            router_confidence=router_confidence,
            assistant_plan_id=assistant_plan_id,
            response_preview=response_preview,
            failure_type=failure_type,
            notes=notes,
        )

    def list_prompt_evaluations(self, limit: int = 20) -> list[PromptEvaluationRecord]:
        return list(self.prompt_evaluation_memory.list_prompt_evaluations(limit))

    def get_prompt_evaluation(self, eval_id: str) -> PromptEvaluationRecord | None:
        return self.prompt_evaluation_memory.get_prompt_evaluation(eval_id)

    def update_prompt_evaluation(
        self,
        eval_id: str,
        *,
        failure_type: str | None = None,
        notes: str | None = None,
    ) -> PromptEvaluationRecord | None:
        return self.prompt_evaluation_memory.update_prompt_evaluation(
            eval_id,
            failure_type=failure_type,
            notes=notes,
        )

    def delete_prompt_evaluation(self, eval_id: str) -> bool:
        return self.prompt_evaluation_memory.delete_prompt_evaluation(eval_id)

    def save_project_workspace(self, name: str, path: str) -> ProjectWorkspace:
        return self.project_memory.save_project(name, path)

    def add_project_memory(
        self,
        project_id: str,
        memory_type: str,
        title: str,
        content: str,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> ProjectMemoryRecord:
        return self.project_scoped_memory.add_project_memory(project_id, memory_type, title, content, tags)

    def list_project_memories(self, project_id: str, memory_type: str | None = None) -> list[ProjectMemoryRecord]:
        return list(self.project_scoped_memory.list_project_memories(project_id, memory_type))

    def get_project_memory(self, project_memory_id: str) -> ProjectMemoryRecord | None:
        return self.project_scoped_memory.get_project_memory(project_memory_id)

    def delete_project_memory(self, project_memory_id: str) -> bool:
        return self.project_scoped_memory.delete_project_memory(project_memory_id)

    def get_current_project_workspace(self) -> ProjectWorkspace | None:
        return self.project_memory.get_current_project()

    def list_project_workspaces(self) -> list[ProjectWorkspace]:
        return self.project_memory.list_projects()

    def select_project_workspace(self, name: str) -> ProjectWorkspace | None:
        return self.project_memory.select_project(name)

    def create_routine(
        self,
        *,
        name: str,
        description: str,
        steps: list[dict[str, object]],
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> RoutineRecord:
        return self.routine_memory.create_routine(name=name, description=description, steps=steps, tags=tags)

    def list_routines(self) -> list[RoutineRecord]:
        return list(self.routine_memory.list_routines())

    def get_routine(self, routine_id: str) -> RoutineRecord | None:
        return self.routine_memory.get_routine(routine_id)

    def delete_routine(self, routine_id: str) -> bool:
        return self.routine_memory.delete_routine(routine_id)

    def record_execution_audit_event(self, event: ExecutionAuditEvent) -> None:
        try:
            self.execution_audit_memory.record_event(event)
        except Exception as error:  # pragma: no cover - defensive path
            self._logger.warning("Failed to persist execution audit event: %s", error)

    def get_recent_execution_audit_events(self, limit: int = 20) -> list[ExecutionAuditEvent]:
        return self.execution_audit_memory.get_recent_events(limit=limit)

    def get_execution_audit_events_by_session(self, session_id: str, limit: int = 20) -> list[ExecutionAuditEvent]:
        return self.execution_audit_memory.get_events_by_session(session_id, limit=limit)

    def get_last_execution_audit_event(self) -> ExecutionAuditEvent | None:
        return self.execution_audit_memory.get_last_event()

    def memory_records_by_tags(self, tags: tuple[str, ...]) -> tuple[MemoryRecord, ...]:
        return self.episodic_memory.query_by_tags(tags)

    def memory_records_by_task(self, task_id: str) -> tuple[MemoryRecord, ...]:
        return self.episodic_memory.query_by_task_id(task_id)

    def cleanup_session(self) -> None:
        self.working_memory.cleanup_session()

    def _record(self, record: MemoryRecord) -> None:
        self.episodic_memory.append_record(record)
        self._dispatch(EventType.MEMORY_RECORD_CREATED.value, {"record": record.to_dict()})

        self.memory_indexer.index(record)
        self._dispatch(EventType.MEMORY_RECORD_INDEXED.value, {"record_id": record.record_id})

        if record.embedding_reference:
            self.semantic_memory.register_embedding_reference(record.record_id, record.embedding_reference)

    def _dispatch(self, event_type: str, payload: dict[str, object]) -> None:
        event = Event.create(source="memory.manager", event_type=event_type, payload=payload)
        self._event_bus.dispatch(event)
