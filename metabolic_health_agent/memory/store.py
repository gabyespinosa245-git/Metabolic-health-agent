"""Persistent SQLite database store for sessions, meal plans, InBody, and lab records."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config.settings import get_settings
from ..observability.pii_redactor import redact_pii, redact_structure


class HealthMemoryStore:
    """SQLite-backed persistent store for multi-turn state and longitudinal health data."""

    def __init__(self, db_path: Path | None = None) -> None:
        settings = get_settings()
        self.db_path = Path(db_path or settings.database_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS session_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memory_summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    turns_compacted INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS weekly_meal_plans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    week_start TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS inbody_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    test_date TEXT NOT NULL UNIQUE,
                    record_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS lab_panels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    panel_date TEXT NOT NULL UNIQUE,
                    panel_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def append_message(self, session_id: str, role: str, content: str) -> None:
        """Persist a PII-redacted conversation turn to SQLite."""
        now = datetime.now(timezone.utc).isoformat()
        clean_content = redact_pii(content)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO session_messages (session_id, role, content, created_at) "
                "VALUES (?, ?, ?, ?)",
                (session_id, role, clean_content, now),
            )

    def get_messages(self, session_id: str) -> list[dict[str, str]]:
        """Retrieve ordered conversation history for a session."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content, created_at FROM session_messages "
                "WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_memory_summary(
        self, session_id: str, summary: str, turns_compacted: int
    ) -> None:
        """Persist a compacted session summary with PII scrubbing."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO memory_summaries (session_id, summary, turns_compacted, created_at) "
                "VALUES (?, ?, ?, ?)",
                (session_id, redact_pii(summary), turns_compacted, now),
            )

    def get_latest_summary(self, session_id: str) -> str | None:
        """Return the most recent compacted memory summary for a session, if any."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT summary FROM memory_summaries WHERE session_id = ? "
                "ORDER BY id DESC LIMIT 1",
                (session_id,),
            ).fetchone()
        return str(row["summary"]) if row else None

    def save_weekly_meal_plan(self, week_start: str, plan: dict[str, Any]) -> int:
        """Persist a confirmed Sunday-to-Saturday weekly meal plan."""
        now = datetime.now(timezone.utc).isoformat()
        clean_plan = redact_structure(plan)
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO weekly_meal_plans (week_start, plan_json, created_at) "
                "VALUES (?, ?, ?)",
                (week_start, json.dumps(clean_plan, ensure_ascii=False), now),
            )
            return int(cursor.lastrowid or 0)

    def get_latest_meal_plan(self) -> dict[str, Any] | None:
        """Return the most recently saved weekly meal plan."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT plan_json FROM weekly_meal_plans ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return json.loads(row["plan_json"]) if row else None

    def upsert_inbody_record(self, test_date: str, record: dict[str, Any]) -> None:
        """Insert or update an InBody scan record keyed by test_date."""
        now = datetime.now(timezone.utc).isoformat()
        clean_record = redact_structure(record)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO inbody_records (test_date, record_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(test_date) DO UPDATE SET
                    record_json = excluded.record_json,
                    created_at = excluded.created_at
                """,
                (test_date, json.dumps(clean_record, ensure_ascii=False), now),
            )

    def list_inbody_records(self) -> list[dict[str, Any]]:
        """Return all persisted InBody records sorted chronologically."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT record_json FROM inbody_records ORDER BY test_date ASC"
            ).fetchall()
        return [json.loads(r["record_json"]) for r in rows]

    def upsert_lab_panel(self, panel_date: str, panel: dict[str, Any]) -> None:
        """Insert or update a clinical lab panel keyed by panel_date."""
        now = datetime.now(timezone.utc).isoformat()
        clean_panel = redact_structure(panel)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO lab_panels (panel_date, panel_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(panel_date) DO UPDATE SET
                    panel_json = excluded.panel_json,
                    created_at = excluded.created_at
                """,
                (panel_date, json.dumps(clean_panel, ensure_ascii=False), now),
            )

    def list_lab_panels(self) -> list[dict[str, Any]]:
        """Return all persisted lab panels sorted chronologically."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT panel_json FROM lab_panels ORDER BY panel_date ASC"
            ).fetchall()
        return [json.loads(r["panel_json"]) for r in rows]


_DEFAULT_STORE: HealthMemoryStore | None = None


def get_memory_store() -> HealthMemoryStore:
    """Return a singleton HealthMemoryStore instance."""
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = HealthMemoryStore()
    return _DEFAULT_STORE
