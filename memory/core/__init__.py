from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from memory.core.contact_memory import ContactMemory, ContactMemoryRecord
    from memory.core.conversation_memory import ConversationMemory, ConversationTurn
    from memory.core.episodic_memory import EpisodicMemory
    from memory.core.execution_audit_memory import ExecutionAuditEvent, ExecutionAuditMemory
    from memory.core.memory_indexer import MemoryIndexer
    from memory.core.memory_manager import MemoryManager
    from memory.core.memory_record import MemoryRecord
    from memory.core.note_memory import NoteEntry, NoteMemory
    from memory.core.preference_memory import PreferenceMemory, PreferenceRecord
    from memory.core.prompt_evaluation_memory import PromptEvaluationMemory, PromptEvaluationRecord
    from memory.core.project_memory import ProjectMemory, ProjectWorkspace
    from memory.core.project_memory_records import ProjectMemoryRecord, ProjectScopedMemory
    from memory.core.routine_memory import RoutineMemory, RoutineRecord, RoutineStep
    from memory.core.session_profile_memory import (
        SessionProfileApp,
        SessionProfileContextItem,
        SessionProfileMemory,
        SessionProfileRecord,
    )
    from memory.core.session_profile_suggestions import SessionProfileSuggestion, SessionProfileSuggestionService
    from memory.core.semantic_memory import SemanticMemory, SemanticRetriever
    from memory.core.task_memory import LocalTask, TaskMemory
    from memory.core.working_memory import WorkingMemory
    from memory.core.workflow_memory import WorkflowMemory, WorkflowRecord, WorkflowStep
    from memory.core.workflow_pattern_memory import WorkflowPatternMemory, WorkflowPatternRecord
    from memory.core.workflow_templates import WorkflowTemplate, WorkflowTemplateService


_EXPORTS = {
    "ContactMemory": ("memory.core.contact_memory", "ContactMemory"),
    "ContactMemoryRecord": ("memory.core.contact_memory", "ContactMemoryRecord"),
    "ConversationMemory": ("memory.core.conversation_memory", "ConversationMemory"),
    "ConversationTurn": ("memory.core.conversation_memory", "ConversationTurn"),
    "EpisodicMemory": ("memory.core.episodic_memory", "EpisodicMemory"),
    "ExecutionAuditEvent": ("memory.core.execution_audit_memory", "ExecutionAuditEvent"),
    "ExecutionAuditMemory": ("memory.core.execution_audit_memory", "ExecutionAuditMemory"),
    "MemoryIndexer": ("memory.core.memory_indexer", "MemoryIndexer"),
    "MemoryManager": ("memory.core.memory_manager", "MemoryManager"),
    "MemoryRecord": ("memory.core.memory_record", "MemoryRecord"),
    "NoteEntry": ("memory.core.note_memory", "NoteEntry"),
    "NoteMemory": ("memory.core.note_memory", "NoteMemory"),
    "PreferenceMemory": ("memory.core.preference_memory", "PreferenceMemory"),
    "PreferenceRecord": ("memory.core.preference_memory", "PreferenceRecord"),
    "PromptEvaluationMemory": ("memory.core.prompt_evaluation_memory", "PromptEvaluationMemory"),
    "PromptEvaluationRecord": ("memory.core.prompt_evaluation_memory", "PromptEvaluationRecord"),
    "ProjectMemory": ("memory.core.project_memory", "ProjectMemory"),
    "ProjectMemoryRecord": ("memory.core.project_memory_records", "ProjectMemoryRecord"),
    "ProjectScopedMemory": ("memory.core.project_memory_records", "ProjectScopedMemory"),
    "ProjectWorkspace": ("memory.core.project_memory", "ProjectWorkspace"),
    "RoutineMemory": ("memory.core.routine_memory", "RoutineMemory"),
    "RoutineRecord": ("memory.core.routine_memory", "RoutineRecord"),
    "RoutineStep": ("memory.core.routine_memory", "RoutineStep"),
    "SessionProfileApp": ("memory.core.session_profile_memory", "SessionProfileApp"),
    "SessionProfileContextItem": ("memory.core.session_profile_memory", "SessionProfileContextItem"),
    "SessionProfileMemory": ("memory.core.session_profile_memory", "SessionProfileMemory"),
    "SessionProfileRecord": ("memory.core.session_profile_memory", "SessionProfileRecord"),
    "SessionProfileSuggestion": ("memory.core.session_profile_suggestions", "SessionProfileSuggestion"),
    "SessionProfileSuggestionService": ("memory.core.session_profile_suggestions", "SessionProfileSuggestionService"),
    "LocalTask": ("memory.core.task_memory", "LocalTask"),
    "SemanticMemory": ("memory.core.semantic_memory", "SemanticMemory"),
    "SemanticRetriever": ("memory.core.semantic_memory", "SemanticRetriever"),
    "TaskMemory": ("memory.core.task_memory", "TaskMemory"),
    "WorkingMemory": ("memory.core.working_memory", "WorkingMemory"),
    "WorkflowMemory": ("memory.core.workflow_memory", "WorkflowMemory"),
    "WorkflowPatternMemory": ("memory.core.workflow_pattern_memory", "WorkflowPatternMemory"),
    "WorkflowPatternRecord": ("memory.core.workflow_pattern_memory", "WorkflowPatternRecord"),
    "WorkflowRecord": ("memory.core.workflow_memory", "WorkflowRecord"),
    "WorkflowStep": ("memory.core.workflow_memory", "WorkflowStep"),
    "WorkflowTemplate": ("memory.core.workflow_templates", "WorkflowTemplate"),
    "WorkflowTemplateService": ("memory.core.workflow_templates", "WorkflowTemplateService"),
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    if name not in _EXPORTS:
        raise AttributeError(name)
    module_name, attribute_name = _EXPORTS[name]
    module = __import__(module_name, fromlist=[attribute_name])
    value = getattr(module, attribute_name)
    globals()[name] = value
    return value
