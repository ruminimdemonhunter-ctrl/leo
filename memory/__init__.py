"""Structured and semantic memory subsystems for persistent cognition state."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from memory.core import EpisodicMemory, MemoryIndexer, MemoryManager, MemoryRecord, SemanticMemory, WorkingMemory, WorkflowMemory
    from memory.repositories import ContextSnapshotRepository, ExecutionRepository, ParsedRequestRepository, TaskRepository


_EXPORTS = {
    "ContextSnapshotRepository": ("memory.repositories.context_snapshot_repository", "ContextSnapshotRepository"),
    "EpisodicMemory": ("memory.core.episodic_memory", "EpisodicMemory"),
    "ExecutionRepository": ("memory.repositories.execution_repository", "ExecutionRepository"),
    "MemoryIndexer": ("memory.core.memory_indexer", "MemoryIndexer"),
    "MemoryManager": ("memory.core.memory_manager", "MemoryManager"),
    "MemoryRecord": ("memory.core.memory_record", "MemoryRecord"),
    "ParsedRequestRepository": ("memory.repositories.parsed_request_repository", "ParsedRequestRepository"),
    "SemanticMemory": ("memory.core.semantic_memory", "SemanticMemory"),
    "TaskRepository": ("memory.repositories.task_repository", "TaskRepository"),
    "WorkingMemory": ("memory.core.working_memory", "WorkingMemory"),
    "WorkflowMemory": ("memory.core.workflow_memory", "WorkflowMemory"),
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
