from __future__ import annotations

import sqlite3
from pathlib import Path

from memory.core.execution_audit_memory import ExecutionAuditEvent


class ExecutionAuditStore:
    """SQLite table access for guarded execution audit events."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def record_event(self, event: ExecutionAuditEvent) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO execution_audit_log (
                    id,
                    session_id,
                    proposal_id,
                    event_type,
                    action_type,
                    target,
                    resolved_command,
                    risk_level,
                    requires_confirmation,
                    confirmed,
                    success,
                    error,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.id,
                    event.session_id,
                    event.proposal_id,
                    event.event_type,
                    event.action_type,
                    event.target,
                    event.resolved_command,
                    event.risk_level,
                    _bool_to_int(event.requires_confirmation),
                    _bool_to_int(event.confirmed),
                    _bool_to_int(event.success),
                    event.error,
                    event.to_dict()["created_at"],
                ),
            )

    def get_recent_events(self, limit: int = 20) -> tuple[ExecutionAuditEvent, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, proposal_id, event_type, action_type, target, resolved_command,
                       risk_level, requires_confirmation, confirmed, success, error, created_at
                FROM execution_audit_log
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return tuple(_row_to_event(row) for row in rows)

    def get_events_by_session(self, session_id: str, limit: int = 20) -> tuple[ExecutionAuditEvent, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, proposal_id, event_type, action_type, target, resolved_command,
                       risk_level, requires_confirmation, confirmed, success, error, created_at
                FROM execution_audit_log
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        return tuple(_row_to_event(row) for row in rows)

    def get_last_event(self) -> ExecutionAuditEvent | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, session_id, proposal_id, event_type, action_type, target, resolved_command,
                       risk_level, requires_confirmation, confirmed, success, error, created_at
                FROM execution_audit_log
                ORDER BY created_at DESC
                LIMIT 1
                """
            ).fetchone()
        return _row_to_event(row) if row is not None else None

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS execution_audit_log (
                    id TEXT PRIMARY KEY,
                    session_id TEXT,
                    proposal_id TEXT,
                    event_type TEXT NOT NULL,
                    action_type TEXT,
                    target TEXT,
                    resolved_command TEXT,
                    risk_level TEXT,
                    requires_confirmation INTEGER,
                    confirmed INTEGER,
                    success INTEGER,
                    error TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_execution_audit_log_created_at ON execution_audit_log(created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_execution_audit_log_session_id ON execution_audit_log(session_id)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _bool_to_int(value: bool | None) -> int | None:
    if value is None:
        return None
    return int(value)


def _row_to_event(row: tuple[object, ...]) -> ExecutionAuditEvent:
    return ExecutionAuditEvent.from_dict(
        {
            "id": row[0],
            "session_id": row[1],
            "proposal_id": row[2],
            "event_type": row[3],
            "action_type": row[4],
            "target": row[5],
            "resolved_command": row[6],
            "risk_level": row[7],
            "requires_confirmation": _nullable_bool(row[8]),
            "confirmed": _nullable_bool(row[9]),
            "success": _nullable_bool(row[10]),
            "error": row[11],
            "created_at": row[12],
        }
    )


def _nullable_bool(value: object) -> bool | None:
    if value is None:
        return None
    return bool(value)
