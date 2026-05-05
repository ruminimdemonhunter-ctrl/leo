from __future__ import annotations

import sqlite3
from pathlib import Path

from memory.core.conversation_memory import ConversationTurn


class ConversationStore:
    """SQLite table access for durable conversation history."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def persist(self, turn: ConversationTurn) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversation_turns (
                    id,
                    session_id,
                    user_message,
                    assistant_response,
                    source,
                    provider,
                    model,
                    success,
                    error,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    turn.id,
                    turn.session_id,
                    turn.user_message,
                    turn.assistant_response,
                    turn.source,
                    turn.provider,
                    turn.model,
                    int(turn.success),
                    turn.error,
                    turn.to_dict()["created_at"],
                ),
            )

    @property
    def db_path(self) -> Path:
        return self._db_path

    def get_recent_turns(self, limit: int = 20) -> tuple[ConversationTurn, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, user_message, assistant_response, source, provider, model, success, error, created_at
                FROM conversation_turns
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return tuple(_row_to_turn(row) for row in rows)

    def get_turns_by_session(self, session_id: str, limit: int = 20) -> tuple[ConversationTurn, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, session_id, user_message, assistant_response, source, provider, model, success, error, created_at
                FROM conversation_turns
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        return tuple(_row_to_turn(row) for row in rows)

    def get_stats(self, current_session_id: str | None = None) -> dict[str, object]:
        with self._connect() as connection:
            totals = connection.execute(
                """
                SELECT
                    COUNT(*) AS total_turns,
                    COUNT(DISTINCT session_id) AS total_sessions,
                    COALESCE(SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END), 0) AS successful_turns,
                    COALESCE(SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END), 0) AS failed_turns,
                    MIN(created_at) AS oldest_turn,
                    MAX(created_at) AS newest_turn
                FROM conversation_turns
                """
            ).fetchone()
            current_session_turns = 0
            if current_session_id:
                current_row = connection.execute(
                    "SELECT COUNT(*) FROM conversation_turns WHERE session_id = ?",
                    (current_session_id,),
                ).fetchone()
                current_session_turns = int(current_row[0]) if current_row is not None else 0

        return {
            "database_path": str(self._db_path),
            "total_turns": int(totals[0]) if totals is not None else 0,
            "total_sessions": int(totals[1]) if totals is not None else 0,
            "successful_turns": int(totals[2]) if totals is not None else 0,
            "failed_turns": int(totals[3]) if totals is not None else 0,
            "current_session_turns": current_session_turns,
            "oldest_turn": totals[4] if totals is not None else None,
            "newest_turn": totals[5] if totals is not None else None,
        }

    def list_sessions(self, limit: int = 10) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    session_id,
                    COUNT(*) AS turn_count,
                    MIN(created_at) AS first_turn,
                    MAX(created_at) AS last_turn
                FROM conversation_turns
                GROUP BY session_id
                ORDER BY last_turn DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "session_id": str(row[0]),
                "turn_count": int(row[1]),
                "first_turn": row[2],
                "last_turn": row[3],
            }
            for row in rows
        ]

    def clear_session(self, session_id: str) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM conversation_turns WHERE session_id = ?",
                (session_id,),
            )
            deleted = cursor.rowcount
        return max(int(deleted), 0)

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS conversation_turns (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    user_message TEXT NOT NULL,
                    assistant_response TEXT,
                    source TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    success INTEGER NOT NULL,
                    error TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_conversation_turns_created_at ON conversation_turns(created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_conversation_turns_session_id ON conversation_turns(session_id)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)


def _row_to_turn(row: tuple[object, ...]) -> ConversationTurn:
    return ConversationTurn.from_dict(
        {
            "id": row[0],
            "session_id": row[1],
            "user_message": row[2],
            "assistant_response": row[3],
            "source": row[4],
            "provider": row[5],
            "model": row[6],
            "success": bool(row[7]),
            "error": row[8],
            "created_at": row[9],
        }
    )
