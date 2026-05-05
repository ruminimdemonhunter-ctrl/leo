from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from execution.core import ExecutionResult


class ExecutionRepository:
    """SQLite-backed execution result repository with migration placeholders."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def persist(self, result: ExecutionResult) -> None:
        payload = json.dumps(result.to_dict(), sort_keys=True)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO execution_results (execution_id, action_id, timestamp, success, payload)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(execution_id) DO UPDATE SET
                    payload = excluded.payload,
                    success = excluded.success
                """,
                (
                    result.execution_id,
                    result.action_id,
                    result.timestamp.isoformat(),
                    int(result.success),
                    payload,
                ),
            )

    def get(self, execution_id: str) -> ExecutionResult | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM execution_results WHERE execution_id = ?",
                (execution_id,),
            ).fetchone()
        if row is None:
            return None
        return ExecutionResult.from_dict(json.loads(str(row[0])))

    def recent(self, limit: int = 20) -> tuple[ExecutionResult, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM execution_results ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return tuple(ExecutionResult.from_dict(json.loads(str(row[0]))) for row in rows)

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS execution_results (
                    execution_id TEXT PRIMARY KEY,
                    action_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_execution_results_timestamp ON execution_results(timestamp DESC)"
            )
            self._run_migrations_placeholder(connection)

    @staticmethod
    def _run_migrations_placeholder(connection: sqlite3.Connection) -> None:
        _ = connection

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)
