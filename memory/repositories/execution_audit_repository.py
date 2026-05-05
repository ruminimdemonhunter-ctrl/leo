from __future__ import annotations

from pathlib import Path

from memory.core.execution_audit_memory import ExecutionAuditEvent
from memory.sqlite.execution_audit_store import ExecutionAuditStore


class ExecutionAuditRepository:
    """Repository facade for guarded execution audit logging."""

    def __init__(self, db_path: str | Path) -> None:
        self._store = ExecutionAuditStore(db_path)

    def record_event(self, event: ExecutionAuditEvent) -> None:
        self._store.record_event(event)

    def get_recent_events(self, limit: int = 20) -> tuple[ExecutionAuditEvent, ...]:
        return self._store.get_recent_events(limit=limit)

    def get_events_by_session(self, session_id: str, limit: int = 20) -> tuple[ExecutionAuditEvent, ...]:
        return self._store.get_events_by_session(session_id, limit=limit)

    def get_last_event(self) -> ExecutionAuditEvent | None:
        return self._store.get_last_event()
