"""
Nexora AI OS — Automation / SourceRegistry
===========================================
SQLite-backed persistent registry that tracks every source ever ingested
by the autonomous learning system.

Database: data/source_registry.db

Each row records a unique source URL along with ingestion statistics,
timestamps, and the last known content hash for change detection.

Thread safety: a threading.Lock guards every DB write operation.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time


_DB_PATH = os.path.join(
    "data",
    "source_registry.db"
)

_RECENT_SECONDS = 86400   # 24 hours


class SourceRegistry:

    def __init__(self):

        os.makedirs(
            os.path.dirname(
                _DB_PATH
            ),
            exist_ok=True,
        )

        self._lock = threading.Lock()

        self._conn = sqlite3.connect(
            _DB_PATH,
            check_same_thread=False,
        )

        self._conn.row_factory = (
            sqlite3.Row
        )

        self._init_schema()

        print(
            "[SourceRegistry] Ready —",
            _DB_PATH,
        )

    # ---------------------------------------------------------
    # SCHEMA
    # ---------------------------------------------------------

    def _init_schema(self):

        with self._lock:

            cur = self._conn.cursor()

            cur.execute("""
                CREATE TABLE IF NOT EXISTS sources (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_url     TEXT    NOT NULL UNIQUE,
                    source_type    TEXT    NOT NULL DEFAULT '',
                    title          TEXT    NOT NULL DEFAULT '',
                    last_ingested  REAL    NOT NULL DEFAULT 0,
                    ingest_count   INTEGER NOT NULL DEFAULT 0,
                    success_count  INTEGER NOT NULL DEFAULT 0,
                    failure_count  INTEGER NOT NULL DEFAULT 0,
                    last_error     TEXT    NOT NULL DEFAULT '',
                    content_hash   TEXT    NOT NULL DEFAULT ''
                )
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_source_url
                ON sources (source_url)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_last_ingested
                ON sources (last_ingested)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_source_type
                ON sources (source_type)
            """)

            self._conn.commit()

    # ---------------------------------------------------------
    # REGISTER SUCCESS
    # ---------------------------------------------------------

    def register_success(
        self,
        source_url:   str,
        source_type:  str = "",
        title:        str = "",
        content_hash: str = "",
    ):
        """
        Record a successful ingestion for source_url.
        Inserts a new row if the URL has not been seen before;
        otherwise increments counters.
        """

        now = time.time()

        with self._lock:

            cur = self._conn.cursor()

            cur.execute(
                "SELECT id FROM sources WHERE source_url = ?",
                (source_url,),
            )

            row = cur.fetchone()

            if row is None:

                cur.execute("""
                    INSERT INTO sources (
                        source_url,
                        source_type,
                        title,
                        last_ingested,
                        ingest_count,
                        success_count,
                        failure_count,
                        last_error,
                        content_hash
                    ) VALUES (?, ?, ?, ?, 1, 1, 0, '', ?)
                """, (
                    source_url,
                    source_type,
                    title,
                    now,
                    content_hash,
                ))

            else:

                cur.execute("""
                    UPDATE sources
                    SET
                        last_ingested = ?,
                        ingest_count  = ingest_count  + 1,
                        success_count = success_count + 1,
                        title         = ?,
                        content_hash  = ?
                    WHERE source_url = ?
                """, (
                    now,
                    title,
                    content_hash,
                    source_url,
                ))

            self._conn.commit()

    # ---------------------------------------------------------
    # REGISTER FAILURE
    # ---------------------------------------------------------

    def register_failure(
        self,
        source_url:  str,
        source_type: str = "",
        error:       str = "",
    ):
        """
        Record a failed ingestion attempt for source_url.
        """

        now = time.time()

        with self._lock:

            cur = self._conn.cursor()

            cur.execute(
                "SELECT id FROM sources WHERE source_url = ?",
                (source_url,),
            )

            row = cur.fetchone()

            if row is None:

                cur.execute("""
                    INSERT INTO sources (
                        source_url,
                        source_type,
                        last_ingested,
                        ingest_count,
                        success_count,
                        failure_count,
                        last_error
                    ) VALUES (?, ?, ?, 1, 0, 1, ?)
                """, (
                    source_url,
                    source_type,
                    now,
                    error,
                ))

            else:

                cur.execute("""
                    UPDATE sources
                    SET
                        last_ingested = ?,
                        ingest_count  = ingest_count  + 1,
                        failure_count = failure_count + 1,
                        last_error    = ?
                    WHERE source_url = ?
                """, (
                    now,
                    error,
                    source_url,
                ))

            self._conn.commit()

    # ---------------------------------------------------------
    # HAS SOURCE
    # ---------------------------------------------------------

    def has_source(
        self,
        source_url: str,
    ) -> bool:
        """
        Return True if source_url exists in the registry.
        """

        with self._lock:

            cur = self._conn.cursor()

            cur.execute(
                "SELECT id FROM sources WHERE source_url = ?",
                (source_url,),
            )

            return cur.fetchone() is not None

    # ---------------------------------------------------------
    # GET SOURCE
    # ---------------------------------------------------------

    def get_source(
        self,
        source_url: str,
    ) -> dict | None:
        """
        Return the full registry row for source_url, or None.
        """

        with self._lock:

            cur = self._conn.cursor()

            cur.execute(
                "SELECT * FROM sources WHERE source_url = ?",
                (source_url,),
            )

            row = cur.fetchone()

            if row is None:
                return None

            return dict(row)

    # ---------------------------------------------------------
    # RECENTLY INGESTED
    # ---------------------------------------------------------

    def recently_ingested(
        self,
        within_seconds: int = _RECENT_SECONDS,
    ) -> list:
        """
        Return all sources ingested within the last N seconds,
        newest first.
        """

        cutoff = time.time() - within_seconds

        with self._lock:

            cur = self._conn.cursor()

            cur.execute("""
                SELECT * FROM sources
                WHERE last_ingested >= ?
                ORDER BY last_ingested DESC
            """, (cutoff,))

            return [
                dict(r) for r in cur.fetchall()
            ]

    # ---------------------------------------------------------
    # TOP SOURCES
    # ---------------------------------------------------------

    def top_sources(
        self,
        limit: int = 10,
    ) -> list:
        """
        Return the top N sources by success_count, descending.
        """

        with self._lock:

            cur = self._conn.cursor()

            cur.execute("""
                SELECT * FROM sources
                ORDER BY success_count DESC
                LIMIT ?
            """, (limit,))

            return [
                dict(r) for r in cur.fetchall()
            ]

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        with self._lock:

            cur = self._conn.cursor()

            cur.execute("""
                SELECT
                    COUNT(*)          AS total,
                    SUM(success_count) AS total_successes,
                    SUM(failure_count) AS total_failures
                FROM sources
            """)

            row = cur.fetchone()

            return {
                "total_sources":   row["total"]           or 0,
                "total_successes": row["total_successes"] or 0,
                "total_failures":  row["total_failures"]  or 0,
            }
