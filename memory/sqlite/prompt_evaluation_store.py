from __future__ import annotations

import sqlite3
from pathlib import Path

from memory.core.prompt_evaluation_memory import PromptEvaluationRecord


class PromptEvaluationStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def create(self, record: PromptEvaluationRecord) -> PromptEvaluationRecord:
        data = record.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO prompt_evaluations (
                    eval_id, prompt, created_at, router_route_type, router_command,
                    router_confidence, assistant_plan_id, response_preview, failure_type, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["eval_id"],
                    data["prompt"],
                    data["created_at"],
                    data["router_route_type"],
                    data["router_command"],
                    data["router_confidence"],
                    data["assistant_plan_id"],
                    data["response_preview"],
                    data["failure_type"],
                    data["notes"],
                ),
            )
        return record

    def list_evaluations(self, limit: int = 20) -> tuple[PromptEvaluationRecord, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT eval_id, prompt, created_at, router_route_type, router_command,
                       router_confidence, assistant_plan_id, response_preview, failure_type, notes
                FROM prompt_evaluations
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return tuple(_row_to_record(row) for row in rows)

    def get(self, eval_id: str) -> PromptEvaluationRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT eval_id, prompt, created_at, router_route_type, router_command,
                       router_confidence, assistant_plan_id, response_preview, failure_type, notes
                FROM prompt_evaluations
                WHERE eval_id = ?
                LIMIT 1
                """,
                (eval_id,),
            ).fetchone()
        return _row_to_record(row) if row is not None else None

    def update(self, record: PromptEvaluationRecord) -> PromptEvaluationRecord:
        data = record.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE prompt_evaluations
                SET failure_type = ?, notes = ?
                WHERE eval_id = ?
                """,
                (data["failure_type"], data["notes"], data["eval_id"]),
            )
        return record

    def delete(self, eval_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM prompt_evaluations WHERE eval_id = ?", (eval_id,))
        return cursor.rowcount > 0

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS prompt_evaluations (
                    eval_id TEXT PRIMARY KEY,
                    prompt TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    router_route_type TEXT,
                    router_command TEXT,
                    router_confidence TEXT,
                    assistant_plan_id TEXT,
                    response_preview TEXT NOT NULL,
                    failure_type TEXT,
                    notes TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_prompt_evaluations_created_at ON prompt_evaluations(created_at DESC)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_record(row: tuple[object, ...]) -> PromptEvaluationRecord:
    return PromptEvaluationRecord.from_dict(
        {
            "eval_id": row[0],
            "prompt": row[1],
            "created_at": row[2],
            "router_route_type": row[3],
            "router_command": row[4],
            "router_confidence": row[5],
            "assistant_plan_id": row[6],
            "response_preview": row[7],
            "failure_type": row[8],
            "notes": row[9],
        }
    )
