from __future__ import annotations

from collections import defaultdict

from memory.core.memory_record import MemoryRecord


class MemoryIndexer:
    """Lightweight in-memory index for memory record tag and source lookups."""

    def __init__(self) -> None:
        self._records_by_id: dict[str, MemoryRecord] = {}
        self._record_ids_by_tag: dict[str, set[str]] = defaultdict(set)
        self._record_ids_by_source: dict[str, set[str]] = defaultdict(set)

    def index(self, record: MemoryRecord) -> None:
        self._records_by_id[record.record_id] = record
        self._record_ids_by_source[record.source].add(record.record_id)

        for tag in record.tags:
            self._record_ids_by_tag[tag].add(record.record_id)

    def query_by_tag(self, tag: str) -> tuple[MemoryRecord, ...]:
        return tuple(
            self._records_by_id[record_id]
            for record_id in sorted(self._record_ids_by_tag.get(tag, set()))
            if record_id in self._records_by_id
        )

    def query_by_source(self, source: str) -> tuple[MemoryRecord, ...]:
        return tuple(
            self._records_by_id[record_id]
            for record_id in sorted(self._record_ids_by_source.get(source, set()))
            if record_id in self._records_by_id
        )
