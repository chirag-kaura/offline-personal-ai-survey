"""Database layer supporting PostgreSQL (Supabase/Render) and SQLite (tests/local dev)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from backend.config import Settings

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]


SCHEMA_SQL_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_ts(value: Any) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    return str(value)


class DuplicateResponseError(Exception):
    """Raised when the same anonymous respondent_id submits twice."""


class Database:
    """Unified transactional database wrapper for PostgreSQL and SQLite."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.is_postgres = settings.is_postgres
        self.database_url = settings.database_url
        if not self.is_postgres:
            self.sqlite_path = self._parse_sqlite_path(self.database_url)
        else:
            self.sqlite_path = ""
            if psycopg is None:
                raise RuntimeError("psycopg is required for PostgreSQL DATABASE_URL")

    @staticmethod
    def _parse_sqlite_path(url: str) -> str:
        if url.startswith("sqlite:///"):
            return url[len("sqlite:///") :]
        if url.startswith("sqlite://"):
            return url[len("sqlite://") :]
        return url

    @contextmanager
    def connect(self) -> Iterator[Any]:
        if self.is_postgres:
            assert psycopg is not None
            conn = psycopg.connect(
                self.database_url,
                row_factory=dict_row,
                connect_timeout=10,
                prepare_threshold=None,  # Safe with Supabase PgBouncer / transaction pooler
            )
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            conn = sqlite3.connect(self.sqlite_path, timeout=15)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def init_schema(self) -> None:
        if self.is_postgres:
            sql_text = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
            with self.connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql_text)
        else:
            with self.connect() as conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS survey_responses (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        respondent_id TEXT NOT NULL UNIQUE,
                        survey_version TEXT NOT NULL DEFAULT 'v2',
                        submitted_at TEXT NOT NULL,
                        duration_seconds INTEGER,
                        utm_source TEXT,
                        utm_medium TEXT,
                        utm_campaign TEXT,
                        utm_content TEXT,
                        privacy_notice_version TEXT NOT NULL DEFAULT '2026-12-v1',
                        answers TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_survey_responses_submitted_at
                        ON survey_responses (submitted_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_survey_responses_utm_source
                        ON survey_responses (utm_source);

                    CREATE TABLE IF NOT EXISTS beta_signups (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        email TEXT NOT NULL UNIQUE,
                        consent INTEGER NOT NULL CHECK (consent = 1),
                        consent_timestamp TEXT NOT NULL,
                        privacy_notice_version TEXT NOT NULL DEFAULT '2026-12-v1',
                        source TEXT NOT NULL DEFAULT 'direct',
                        utm_medium TEXT,
                        utm_campaign TEXT,
                        utm_content TEXT,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_beta_signups_created_at
                        ON beta_signups (created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_beta_signups_source
                        ON beta_signups (source);

                    CREATE TABLE IF NOT EXISTS analytics_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        respondent_id TEXT NOT NULL,
                        event_name TEXT NOT NULL,
                        survey_stage INTEGER,
                        event_timestamp TEXT NOT NULL,
                        utm_source TEXT,
                        utm_medium TEXT,
                        utm_campaign TEXT,
                        utm_content TEXT,
                        metadata TEXT NOT NULL DEFAULT '{}'
                    );
                    CREATE INDEX IF NOT EXISTS idx_analytics_events_timestamp
                        ON analytics_events (event_timestamp DESC);
                    CREATE INDEX IF NOT EXISTS idx_analytics_events_name_stage
                        ON analytics_events (event_name, survey_stage);
                    CREATE UNIQUE INDEX IF NOT EXISTS uq_analytics_events_milestone
                        ON analytics_events (respondent_id, event_name, COALESCE(survey_stage, -1))
                        WHERE event_name <> 'survey_error';
                    """
                )

    def health_check(self) -> bool:
        with self.connect() as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 AS ok")
                    row = cur.fetchone()
                    return bool(row and row["ok"] == 1)
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return bool(row and row["ok"] == 1)

    def insert_response(
        self,
        *,
        respondent_id: str,
        survey_version: str,
        duration_seconds: Optional[int],
        utm_source: Optional[str],
        utm_medium: Optional[str],
        utm_campaign: Optional[str],
        utm_content: Optional[str],
        privacy_notice_version: str,
        answers: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now()
        answers_json = json.dumps(answers, ensure_ascii=False)
        if self.is_postgres:
            assert psycopg is not None
            try:
                with self.connect() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO survey_responses (
                                respondent_id, survey_version, submitted_at, duration_seconds,
                                utm_source, utm_medium, utm_campaign, utm_content,
                                privacy_notice_version, answers
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                            RETURNING id, submitted_at
                            """,
                            (
                                respondent_id,
                                survey_version,
                                now,
                                duration_seconds,
                                utm_source,
                                utm_medium,
                                utm_campaign,
                                utm_content,
                                privacy_notice_version,
                                answers_json,
                            ),
                        )
                        row = cur.fetchone()
                        return {"id": row["id"], "submitted_at": _normalize_ts(row["submitted_at"])}
            except psycopg.errors.UniqueViolation as exc:
                raise DuplicateResponseError("Response already recorded for this anonymous respondent") from exc
        else:
            try:
                with self.connect() as conn:
                    cur = conn.execute(
                        """
                        INSERT INTO survey_responses (
                            respondent_id, survey_version, submitted_at, duration_seconds,
                            utm_source, utm_medium, utm_campaign, utm_content,
                            privacy_notice_version, answers
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            respondent_id,
                            survey_version,
                            now.isoformat(),
                            duration_seconds,
                            utm_source,
                            utm_medium,
                            utm_campaign,
                            utm_content,
                            privacy_notice_version,
                            answers_json,
                        ),
                    )
                    return {"id": cur.lastrowid, "submitted_at": now.isoformat()}
            except sqlite3.IntegrityError as exc:
                raise DuplicateResponseError("Response already recorded for this anonymous respondent") from exc

    def insert_beta_signup(
        self,
        *,
        email: str,
        consent: bool,
        privacy_notice_version: str,
        source: str,
        utm_medium: Optional[str],
        utm_campaign: Optional[str],
        utm_content: Optional[str],
    ) -> dict[str, Any]:
        now = utc_now()
        normalized_email = email.strip().lower()
        if self.is_postgres:
            assert psycopg is not None
            try:
                with self.connect() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO beta_signups (
                                email, consent, consent_timestamp, privacy_notice_version,
                                source, utm_medium, utm_campaign, utm_content, created_at
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            RETURNING id
                            """,
                            (
                                normalized_email,
                                consent,
                                now,
                                privacy_notice_version,
                                source,
                                utm_medium,
                                utm_campaign,
                                utm_content,
                                now,
                            ),
                        )
                        row = cur.fetchone()
                        return {"ok": True, "already_registered": False, "id": row["id"]}
            except psycopg.errors.UniqueViolation:
                return {"ok": True, "already_registered": True}
        else:
            try:
                with self.connect() as conn:
                    cur = conn.execute(
                        """
                        INSERT INTO beta_signups (
                            email, consent, consent_timestamp, privacy_notice_version,
                            source, utm_medium, utm_campaign, utm_content, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            normalized_email,
                            1 if consent else 0,
                            now.isoformat(),
                            privacy_notice_version,
                            source,
                            utm_medium,
                            utm_campaign,
                            utm_content,
                            now.isoformat(),
                        ),
                    )
                    return {"ok": True, "already_registered": False, "id": cur.lastrowid}
            except sqlite3.IntegrityError:
                return {"ok": True, "already_registered": True}

    def insert_event(
        self,
        *,
        respondent_id: str,
        event_name: str,
        survey_stage: Optional[int],
        utm_source: Optional[str],
        utm_medium: Optional[str],
        utm_campaign: Optional[str],
        utm_content: Optional[str],
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now()
        meta_json = json.dumps(metadata, ensure_ascii=False)
        if self.is_postgres:
            with self.connect() as conn:
                with conn.cursor() as cur:
                    if event_name == "survey_error":
                        cur.execute(
                            """
                            INSERT INTO analytics_events (
                                respondent_id, event_name, survey_stage, event_timestamp,
                                utm_source, utm_medium, utm_campaign, utm_content, metadata
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                            RETURNING id
                            """,
                            (
                                respondent_id,
                                event_name,
                                survey_stage,
                                now,
                                utm_source,
                                utm_medium,
                                utm_campaign,
                                utm_content,
                                meta_json,
                            ),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO analytics_events (
                                respondent_id, event_name, survey_stage, event_timestamp,
                                utm_source, utm_medium, utm_campaign, utm_content, metadata
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                            ON CONFLICT (respondent_id, event_name, COALESCE(survey_stage, -1))
                            WHERE event_name <> 'survey_error'
                            DO NOTHING
                            RETURNING id
                            """,
                            (
                                respondent_id,
                                event_name,
                                survey_stage,
                                now,
                                utm_source,
                                utm_medium,
                                utm_campaign,
                                utm_content,
                                meta_json,
                            ),
                        )
                    row = cur.fetchone()
                    return {"ok": True, "deduplicated": row is None}
        else:
            with self.connect() as conn:
                sql = (
                    """
                    INSERT OR IGNORE INTO analytics_events (
                        respondent_id, event_name, survey_stage, event_timestamp,
                        utm_source, utm_medium, utm_campaign, utm_content, metadata
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """
                    if event_name != "survey_error"
                    else """
                    INSERT INTO analytics_events (
                        respondent_id, event_name, survey_stage, event_timestamp,
                        utm_source, utm_medium, utm_campaign, utm_content, metadata
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """
                )
                cur = conn.execute(
                    sql,
                    (
                        respondent_id,
                        event_name,
                        survey_stage,
                        now.isoformat(),
                        utm_source,
                        utm_medium,
                        utm_campaign,
                        utm_content,
                        meta_json,
                    ),
                )
                return {"ok": True, "deduplicated": cur.rowcount == 0}

    def fetch_responses(self) -> list[dict[str, Any]]:
        query = """
            SELECT id, respondent_id, survey_version, submitted_at, duration_seconds,
                   utm_source, utm_medium, utm_campaign, utm_content,
                   privacy_notice_version, answers
            FROM survey_responses
            ORDER BY submitted_at DESC
        """
        with self.connect() as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
            else:
                rows = [dict(r) for r in conn.execute(query).fetchall()]

        result: list[dict[str, Any]] = []
        for r in rows:
            ans = r["answers"]
            if isinstance(ans, str):
                ans = json.loads(ans)
            result.append(
                {
                    "id": r["id"],
                    "respondent_id": r["respondent_id"],
                    "survey_version": r["survey_version"],
                    "submitted_at": _normalize_ts(r["submitted_at"]),
                    "duration_seconds": r["duration_seconds"],
                    "utm_source": r["utm_source"],
                    "utm_medium": r["utm_medium"],
                    "utm_campaign": r["utm_campaign"],
                    "utm_content": r["utm_content"],
                    "privacy_notice_version": r["privacy_notice_version"],
                    "answers": ans,
                }
            )
        return result

    def fetch_beta_signups_meta(self) -> list[dict[str, Any]]:
        """Fetch non-PII metadata for beta signup analytics (never returns emails)."""
        query = """
            SELECT id, source, utm_medium, utm_campaign, utm_content, created_at
            FROM beta_signups
            ORDER BY created_at DESC
        """
        with self.connect() as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
            else:
                rows = [dict(r) for r in conn.execute(query).fetchall()]

        return [
            {
                "id": r["id"],
                "source": r["source"],
                "utm_medium": r["utm_medium"],
                "utm_campaign": r["utm_campaign"],
                "utm_content": r["utm_content"],
                "created_at": _normalize_ts(r["created_at"]),
            }
            for r in rows
        ]

    def fetch_beta_signups_full(self) -> list[dict[str, Any]]:
        """Fetch opted-in beta tester contact records for authorized admin export only.

        Strictly isolated from survey_responses (no respondent_id or answer data).
        """
        query = """
            SELECT id, email, consent, consent_timestamp, privacy_notice_version,
                   source, utm_medium, utm_campaign, utm_content, created_at
            FROM beta_signups
            ORDER BY created_at DESC
        """
        with self.connect() as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
            else:
                rows = [dict(r) for r in conn.execute(query).fetchall()]

        return [
            {
                "id": r["id"],
                "email": r["email"],
                "consent": bool(r["consent"]),
                "consent_timestamp": _normalize_ts(r["consent_timestamp"]),
                "privacy_notice_version": r["privacy_notice_version"],
                "source": r["source"],
                "utm_medium": r["utm_medium"],
                "utm_campaign": r["utm_campaign"],
                "utm_content": r["utm_content"],
                "created_at": _normalize_ts(r["created_at"]),
            }
            for r in rows
        ]

    def fetch_events(self) -> list[dict[str, Any]]:
        query = """
            SELECT id, respondent_id, event_name, survey_stage, event_timestamp,
                   utm_source, utm_medium, utm_campaign, utm_content, metadata
            FROM analytics_events
            ORDER BY event_timestamp DESC
        """
        with self.connect() as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
            else:
                rows = [dict(r) for r in conn.execute(query).fetchall()]

        result: list[dict[str, Any]] = []
        for r in rows:
            meta = r["metadata"]
            if isinstance(meta, str):
                meta = json.loads(meta)
            result.append(
                {
                    "id": r["id"],
                    "respondent_id": r["respondent_id"],
                    "event_name": r["event_name"],
                    "survey_stage": r["survey_stage"],
                    "event_timestamp": _normalize_ts(r["event_timestamp"]),
                    "utm_source": r["utm_source"],
                    "utm_medium": r["utm_medium"],
                    "utm_campaign": r["utm_campaign"],
                    "utm_content": r["utm_content"],
                    "metadata": meta,
                }
            )
        return result

    def delete_response(self, respondent_id: str) -> dict[str, int]:
        """Delete an anonymous respondent's survey response and analytics events."""
        with self.connect() as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM survey_responses WHERE respondent_id = %s", (respondent_id,))
                    r_deleted = cur.rowcount
                    cur.execute("DELETE FROM analytics_events WHERE respondent_id = %s", (respondent_id,))
                    e_deleted = cur.rowcount
            else:
                cur1 = conn.execute("DELETE FROM survey_responses WHERE respondent_id = ?", (respondent_id,))
                r_deleted = cur1.rowcount
                cur2 = conn.execute("DELETE FROM analytics_events WHERE respondent_id = ?", (respondent_id,))
                e_deleted = cur2.rowcount
        return {"responses_deleted": r_deleted, "events_deleted": e_deleted}

    def delete_beta_signup(self, email: str) -> int:
        normalized_email = email.strip().lower()
        with self.connect() as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM beta_signups WHERE email = %s", (normalized_email,))
                    return cur.rowcount
            cur = conn.execute("DELETE FROM beta_signups WHERE email = ?", (normalized_email,))
            return cur.rowcount
