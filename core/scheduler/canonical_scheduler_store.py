"""
Canonical scheduler persistence store.

NAOA-NEXT-18D

The store owns scheduling state only.

It does NOT:
- execute tasks
- construct RuntimeKernel
- construct RuntimeScheduler
- own AgentLoop
- own TaskEngine
- own a background thread

Execution of a claimed schedule remains the responsibility of
the canonical execution path.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from typing import Any

from config import get_data_dir


_DEFAULT_DB_PATH = os.path.join(
    str(get_data_dir()),
    "canonical_scheduler.db",
)


class CanonicalSchedulerStore:
    """
    Persistent, thread-safe scheduler state store.

    SQLite WAL mode is used so readers do not unnecessarily block
    writers. Claiming a due schedule is protected by an IMMEDIATE
    transaction so one schedule cannot be claimed twice.
    """

    def __init__(
        self,
        db_path: str = _DEFAULT_DB_PATH,
    ) -> None:

        self._db_path = db_path

        os.makedirs(
            os.path.dirname(
                os.path.abspath(db_path)
            ),
            exist_ok=True,
        )

        self._lock = threading.Lock()

        self._conn = sqlite3.connect(
            db_path,
            check_same_thread=False,
            timeout=30.0,
        )

        self._conn.row_factory = sqlite3.Row

        self._conn.execute(
            "PRAGMA journal_mode=WAL;"
        )

        self._conn.execute(
            "PRAGMA synchronous=NORMAL;"
        )

        self._init_schema()

    # ---------------------------------------------------------
    # SCHEMA
    # ---------------------------------------------------------

    def _init_schema(self) -> None:

        with self._lock:

            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schedules (
                    schedule_id         TEXT PRIMARY KEY,
                    session_id          TEXT NOT NULL,
                    query_string        TEXT NOT NULL,
                    due_at              REAL NOT NULL,
                    status              TEXT NOT NULL DEFAULT 'pending',
                    created_at          REAL NOT NULL,
                    updated_at          REAL NOT NULL,
                    execution_task_id   TEXT DEFAULT '',
                    attempt_count       INTEGER NOT NULL DEFAULT 0,
                    last_error          TEXT DEFAULT ''
                )
                """
            )

            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_scheduler_due
                ON schedules (status, due_at)
                """
            )

            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_scheduler_session
                ON schedules (session_id)
                """
            )

            self._conn.commit()

    # ---------------------------------------------------------
    # CREATE
    # ---------------------------------------------------------

    def create(
        self,
        *,
        session_id: str,
        query_string: str,
        due_at: float,
        schedule_id: str | None = None,
    ) -> dict[str, Any]:

        if not isinstance(session_id, str):
            raise TypeError(
                "session_id must be a string."
            )

        if not session_id.strip():
            raise ValueError(
                "session_id must not be empty."
            )

        if not isinstance(query_string, str):
            raise TypeError(
                "query_string must be a string."
            )

        if not query_string.strip():
            raise ValueError(
                "query_string must not be empty."
            )

        if not isinstance(due_at, (int, float)):
            raise TypeError(
                "due_at must be numeric."
            )

        if schedule_id is None:
            schedule_id = str(
                uuid.uuid4()
            )

        if not isinstance(schedule_id, str):
            raise TypeError(
                "schedule_id must be a string."
            )

        if not schedule_id.strip():
            raise ValueError(
                "schedule_id must not be empty."
            )

        now = time.time()

        record = {
            "schedule_id": schedule_id,
            "session_id": session_id,
            "query_string": query_string,
            "due_at": float(due_at),
            "status": "pending",
            "created_at": now,
            "updated_at": now,
            "execution_task_id": "",
            "attempt_count": 0,
            "last_error": "",
        }

        with self._lock:

            self._conn.execute(
                """
                INSERT INTO schedules (
                    schedule_id,
                    session_id,
                    query_string,
                    due_at,
                    status,
                    created_at,
                    updated_at,
                    execution_task_id,
                    attempt_count,
                    last_error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["schedule_id"],
                    record["session_id"],
                    record["query_string"],
                    record["due_at"],
                    record["status"],
                    record["created_at"],
                    record["updated_at"],
                    record["execution_task_id"],
                    record["attempt_count"],
                    record["last_error"],
                ),
            )

            self._conn.commit()

        return dict(record)

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get(
        self,
        schedule_id: str,
    ) -> dict[str, Any] | None:

        with self._lock:

            row = self._conn.execute(
                """
                SELECT *
                FROM schedules
                WHERE schedule_id = ?
                """,
                (schedule_id,),
            ).fetchone()

        if row is None:
            return None

        return dict(row)

    # ---------------------------------------------------------
    # LIST DUE
    # ---------------------------------------------------------

    def list_due(
        self,
        *,
        now: float | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:

        if now is None:
            now = time.time()

        if limit < 1:
            raise ValueError(
                "limit must be >= 1."
            )

        with self._lock:

            rows = self._conn.execute(
                """
                SELECT *
                FROM schedules
                WHERE status = 'pending'
                  AND due_at <= ?
                ORDER BY due_at ASC
                LIMIT ?
                """,
                (
                    float(now),
                    int(limit),
                ),
            ).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    # ---------------------------------------------------------
    # CLAIM ONE DUE SCHEDULE
    # ---------------------------------------------------------

    def claim_due(
        self,
        *,
        now: float | None = None,
    ) -> dict[str, Any] | None:

        if now is None:
            now = time.time()

        claim_time = float(now)
        with self._lock:

            self._conn.execute(
                "BEGIN IMMEDIATE"
            )

            try:

                row = self._conn.execute(
                    """
                    SELECT *
                    FROM schedules
                    WHERE status = 'pending'
                      AND due_at <= ?
                    ORDER BY due_at ASC
                    LIMIT 1
                    """,
                    (float(now),),
                ).fetchone()

                if row is None:
                    self._conn.commit()
                    return None

                schedule_id = row["schedule_id"]

                updated = self._conn.execute(
                    """
                    UPDATE schedules
                    SET status = 'claimed',
                        updated_at = ?,
                        attempt_count = attempt_count + 1
                    WHERE schedule_id = ?
                      AND status = 'pending'
                    """,
                    (
                        claim_time,
                        schedule_id,
                    ),
                )

                if updated.rowcount != 1:
                    self._conn.rollback()
                    return None

                claimed = self._conn.execute(
                    """
                    SELECT *
                    FROM schedules
                    WHERE schedule_id = ?
                    """,
                    (schedule_id,),
                ).fetchone()

                self._conn.commit()

                return dict(claimed)

            except Exception:
                self._conn.rollback()
                raise

    # ---------------------------------------------------------
    # BIND EXECUTION TASK
    # ---------------------------------------------------------

    def bind_execution_task(
        self,
        schedule_id: str,
        execution_task_id: str,
        *,
        now: float | None = None,
    ) -> bool:

        if not isinstance(execution_task_id, str):
            raise TypeError(
                "execution_task_id must be a string."
            )

        if not execution_task_id.strip():
            raise ValueError(
                "execution_task_id must not be empty."
            )

        if now is None:
            now = time.time()
        with self._lock:

            cursor = self._conn.execute(
                """
                UPDATE schedules
                SET execution_task_id = ?,
                    updated_at = ?
                WHERE schedule_id = ?
                  AND status = 'claimed'
                  AND execution_task_id = ''
                """,
                (
                    execution_task_id,
                    float(now),
                    schedule_id,
                ),
            )

            self._conn.commit()

            return cursor.rowcount == 1

    # ---------------------------------------------------------
    # RECOVER STALE CLAIMS
    # ---------------------------------------------------------

    def recover_stale_claims(
        self,
        *,
        stale_after_seconds: float,
        max_attempts: int = 3,
        now: float | None = None,
    ) -> dict[str, int]:

        if stale_after_seconds <= 0:
            raise ValueError(
                "stale_after_seconds must be greater than 0."
            )

        if max_attempts < 1:
            raise ValueError(
                "max_attempts must be >= 1."
            )

        if now is None:
            now = time.time()

        cutoff = float(now) - float(
            stale_after_seconds
        )

        recovered = 0
        failed = 0

        with self._lock:

            self._conn.execute(
                "BEGIN IMMEDIATE"
            )

            try:

                rows = self._conn.execute(
                    """
                    SELECT
                        schedule_id,
                        attempt_count,
                        execution_task_id
                    FROM schedules
                    WHERE status = 'claimed'
                      AND updated_at <= ?
                    ORDER BY updated_at ASC
                    """,
                    (cutoff,),
                ).fetchall()

                for row in rows:

                    schedule_id = row["schedule_id"]
                    attempts = int(
                        row["attempt_count"]
                    )
                    execution_task_id = (
                        row["execution_task_id"]
                    )

                    # A claimed item that already has an execution
                    # task must never be replayed automatically.
                    if (
                        execution_task_id
                        and execution_task_id.strip()
                    ):
                        cursor = self._conn.execute(
                            """
                            UPDATE schedules
                            SET status = 'failed',
                                last_error = ?,
                                updated_at = ?
                            WHERE schedule_id = ?
                              AND status = 'claimed'
                            """,
                            (
                                (
                                    "Stale scheduler claim has an "
                                    "execution_task_id and cannot be "
                                    "automatically replayed."
                                ),
                                time.time(),
                                schedule_id,
                            ),
                        )

                        if cursor.rowcount == 1:
                            failed += 1

                        continue

                    if attempts < max_attempts:

                        cursor = self._conn.execute(
                            """
                            UPDATE schedules
                            SET status = 'pending',
                                updated_at = ?
                            WHERE schedule_id = ?
                              AND status = 'claimed'
                            """,
                            (
                                time.time(),
                                schedule_id,
                            ),
                        )

                        if cursor.rowcount == 1:
                            recovered += 1

                    else:

                        cursor = self._conn.execute(
                            """
                            UPDATE schedules
                            SET status = 'failed',
                                last_error = ?,
                                updated_at = ?
                            WHERE schedule_id = ?
                              AND status = 'claimed'
                            """,
                            (
                                (
                                    "Scheduler claim became stale "
                                    f"after {attempts} attempts."
                                ),
                                time.time(),
                                schedule_id,
                            ),
                        )

                        if cursor.rowcount == 1:
                            failed += 1

                self._conn.commit()

            except Exception:
                self._conn.rollback()
                raise

        return {
            "recovered": recovered,
            "failed": failed,
        }

    # ---------------------------------------------------------
    # MARK COMPLETE
    # ---------------------------------------------------------

    def mark_complete(
        self,
        schedule_id: str,
        *,
        execution_task_id: str = "",
    ) -> bool:

        with self._lock:

            cursor = self._conn.execute(
                """
                UPDATE schedules
                SET status = 'completed',
                    execution_task_id = ?,
                    updated_at = ?
                WHERE schedule_id = ?
                  AND status = 'claimed'
                """,
                (
                    execution_task_id,
                    time.time(),
                    schedule_id,
                ),
            )

            self._conn.commit()

            return cursor.rowcount == 1

    # ---------------------------------------------------------
    # MARK FAILED
    # ---------------------------------------------------------

    def mark_failed(
        self,
        schedule_id: str,
        *,
        error: str = "",
    ) -> bool:

        with self._lock:

            cursor = self._conn.execute(
                """
                UPDATE schedules
                SET status = 'failed',
                    last_error = ?,
                    updated_at = ?
                WHERE schedule_id = ?
                  AND status = 'claimed'
                """,
                (
                    error,
                    time.time(),
                    schedule_id,
                ),
            )

            self._conn.commit()

            return cursor.rowcount == 1

    # ---------------------------------------------------------
    # CANCEL
    # ---------------------------------------------------------

    def cancel(
        self,
        schedule_id: str,
    ) -> bool:

        with self._lock:

            cursor = self._conn.execute(
                """
                UPDATE schedules
                SET status = 'cancelled',
                    updated_at = ?
                WHERE schedule_id = ?
                  AND status IN ('pending', 'claimed')
                """,
                (
                    time.time(),
                    schedule_id,
                ),
            )

            self._conn.commit()

            return cursor.rowcount == 1

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict[str, int]:

        with self._lock:

            rows = self._conn.execute(
                """
                SELECT status, COUNT(*) AS count
                FROM schedules
                GROUP BY status
                """
            ).fetchall()

        summary = {
            "pending": 0,
            "claimed": 0,
            "completed": 0,
            "failed": 0,
            "cancelled": 0,
        }

        for row in rows:
            summary[row["status"]] = row["count"]

        summary["total"] = sum(
            summary.values()
        )

        return summary

    # ---------------------------------------------------------
    # CLOSE
    # ---------------------------------------------------------

    def close(self) -> None:

        with self._lock:
            self._conn.close()

