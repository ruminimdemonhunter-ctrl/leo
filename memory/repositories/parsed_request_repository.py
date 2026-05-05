from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from perception.text.intent_models import ParsedRequest


class ParsedRequestRepository:
    """SQLite-backed parsed request repository for semantic request history."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def persist(self, request: ParsedRequest) -> None:
        payload = json.dumps(request.to_dict(), sort_keys=True)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO parsed_requests (request_id, received_at, intent_type, payload)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(request_id) DO UPDATE SET
                    intent_type = excluded.intent_type,
                    payload = excluded.payload
                """,
                (
                    request.request_id,
                    request.received_at.isoformat(),
                    request.intent.intent_type,
                    payload,
                ),
            )

    def get(self, request_id: str) -> ParsedRequest | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM parsed_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        if row is None:
            return None
        return ParsedRequest.from_dict(json.loads(str(row[0])))

    def recent(self, limit: int = 20) -> tuple[ParsedRequest, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM parsed_requests ORDER BY received_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return tuple(ParsedRequest.from_dict(json.loads(str(row[0]))) for row in rows)

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS parsed_requests (
                    request_id TEXT PRIMARY KEY,
                    received_at TEXT NOT NULL,
                    intent_type TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_parsed_requests_received_at ON parsed_requests(received_at DESC)"
            )
            self._run_migrations_placeholder(connection)

    @staticmethod
    def _run_migrations_placeholder(connection: sqlite3.Connection) -> None:
        _ = connection

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)
