from __future__ import annotations

from abc import ABC, abstractmethod

from memory.core.memory_record import MemoryRecord


class SemanticRetriever(ABC):
    @abstractmethod
    def retrieve(self, query: str, *, limit: int = 5) -> tuple[MemoryRecord, ...]:
        """Retrieve semantically related memory records."""


class SemanticMemory(SemanticRetriever):
    """Placeholder semantic memory layer for future embedding-backed retrieval."""

    def __init__(self, *, enabled: bool = False) -> None:
        self._enabled = enabled
        self._embedding_refs: dict[str, str] = {}
        self._semantic_index: dict[str, tuple[str, ...]] = {}

    def register_embedding_reference(self, record_id: str, embedding_reference: str) -> None:
        self._embedding_refs[record_id] = embedding_reference
        self._semantic_index[record_id] = (embedding_reference,)

    def embedding_reference_for(self, record_id: str) -> str | None:
        return self._embedding_refs.get(record_id)

    def retrieve(self, query: str, *, limit: int = 5) -> tuple[MemoryRecord, ...]:
        _ = query
        _ = limit
        return ()

    @property
    def enabled(self) -> bool:
        return self._enabled
