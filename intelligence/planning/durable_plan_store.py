from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from intelligence.planning.plan_checkpoint import PlanCheckpoint
from intelligence.planning.plan_graph import PlanGraph
from intelligence.planning.plan_step import PlanStepStatus


class DurablePlanStore:
    """SQLite-backed durable plan and checkpoint store."""

    def __init__(self, db_path: str | Path = "data/sqlite/leo_plans.db") -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def persist_plan(self, plan: PlanGraph) -> None:
        payload = json.dumps(plan.to_dict(), sort_keys=True)
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO durable_plans (plan_id, status, updated_at, payload)
                    VALUES (?, ?, CURRENT_TIMESTAMP, ?)
                    ON CONFLICT(plan_id) DO UPDATE SET
                        status = excluded.status,
                        updated_at = excluded.updated_at,
                        payload = excluded.payload
                    """,
                    (plan.plan_id, self._plan_status(plan), payload),
                )

    def get_plan(self, plan_id: str) -> PlanGraph | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT payload FROM durable_plans WHERE plan_id = ?",
                (plan_id,),
            ).fetchone()
        if row is None:
            return None
        return PlanGraph.from_dict(json.loads(str(row[0])))

    def load_incomplete_plans(self) -> tuple[PlanGraph, ...]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT payload FROM durable_plans
                WHERE status = 'incomplete'
                ORDER BY updated_at ASC
                """
            ).fetchall()
        return tuple(PlanGraph.from_dict(json.loads(str(row[0]))) for row in rows)

    def create_checkpoint(self, checkpoint: PlanCheckpoint, *, plan: PlanGraph | None = None) -> None:
        payload = json.dumps(checkpoint.to_dict(), sort_keys=True)
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO plan_checkpoints (checkpoint_id, plan_id, timestamp, payload)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        checkpoint.checkpoint_id,
                        checkpoint.plan_id,
                        checkpoint.timestamp.isoformat(),
                        payload,
                    ),
                )
        if plan is not None:
            self.persist_plan(plan)

    def latest_checkpoint(self, plan_id: str) -> PlanCheckpoint | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT payload FROM plan_checkpoints
                WHERE plan_id = ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                (plan_id,),
            ).fetchone()
        if row is None:
            return None
        return PlanCheckpoint.from_dict(json.loads(str(row[0])))

    def checkpoints(self, plan_id: str) -> tuple[PlanCheckpoint, ...]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT payload FROM plan_checkpoints
                WHERE plan_id = ?
                ORDER BY timestamp ASC
                """,
                (plan_id,),
            ).fetchall()
        return tuple(PlanCheckpoint.from_dict(json.loads(str(row[0]))) for row in rows)

    def _ensure_schema(self) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS durable_plans (
                        plan_id TEXT PRIMARY KEY,
                        status TEXT NOT NULL,
                        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        payload TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS plan_checkpoints (
                        checkpoint_id TEXT PRIMARY KEY,
                        plan_id TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        payload TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_durable_plans_status ON durable_plans(status, updated_at)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_plan_checkpoints_plan_id ON plan_checkpoints(plan_id, timestamp)"
                )
                self._run_migrations_placeholder(connection)

    @staticmethod
    def _run_migrations_placeholder(connection: sqlite3.Connection) -> None:
        _ = connection

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    @staticmethod
    def _plan_status(plan: PlanGraph) -> str:
        terminal = {PlanStepStatus.COMPLETED, PlanStepStatus.FAILED, PlanStepStatus.BLOCKED}
        return "complete" if all(step.status in terminal for step in plan.steps) else "incomplete"
