from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from perception.system_monitor.state_snapshot import StateSnapshot


class ContextSnapshotRepository:
    """SQLite-backed repository for persisted contextual state snapshots."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def persist(self, snapshot: StateSnapshot) -> None:
        payload = json.dumps(snapshot.to_dict(), sort_keys=True)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO context_snapshots (snapshot_id, timestamp, payload)
                VALUES (?, ?, ?)
                """,
                (f"{snapshot.timestamp.isoformat()}::{len(payload)}", snapshot.timestamp.isoformat(), payload),
            )

    def recent(self, limit: int = 20) -> tuple[StateSnapshot, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM context_snapshots ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return tuple(StateSnapshot.from_dict(json.loads(str(row[0]))) for row in rows)

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS context_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_context_snapshots_timestamp ON context_snapshots(timestamp DESC)"
            )
            self._run_migrations_placeholder(connection)

    @staticmethod
    def _run_migrations_placeholder(connection: sqlite3.Connection) -> None:
        _ = connection

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)
