"""
Nexora AI OS — Learning / SourceTracker
=========================================
Persistent audit trail for all content ingested by the Nexora learning
system.  Tracks source type, URL, content hash, ingestion timestamps, and
repeat-visit counts.

Responsibilities
----------------
1. DEDUPLICATION — reject content whose hash was already ingested.
2. PROVENANCE    — record exactly where each memory record came from.
3. HISTORY       — maintain a time-ordered ingestion log per source URL.
4. FRESHNESS     — surface stale sources (ingested > N days ago) for
                   re-ingestion if required.

Storage
-------
SQLite file at  data/nexora_sources.db  (respects NEXORA_DATA_DIR env var).

Two tables:
  source_records  — one row per unique (source_type, source_url)
  ingestion_log   — append-only log of every ingestion event

Design principles
-----------------
* Write-heavy in batch mode — all inserts use transactions.
* Read-heavy in normal use — has_been_ingested() is O(1) indexed lookup.
* Never modifies memory_records directly — that is MemoryPipeline's domain.
* Thread-safe at the connection level (check_same_thread=False + WAL mode).
"""

from __future__ import annotations

from config import get_data_dir
import hashlib
import os
import sqlite3
import time
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

_DATA_DIR = str(get_data_dir())
_DB_PATH  = os.path.join(_DATA_DIR, "nexora_sources.db")

# Freshness threshold: sources older than this many days are considered stale
_DEFAULT_FRESHNESS_DAYS = 30


# ---------------------------------------------------------------------------
# SQL SCHEMA
# ---------------------------------------------------------------------------

_CREATE_SOURCE_RECORDS = """
CREATE TABLE IF NOT EXISTS source_records (
    source_id       TEXT PRIMARY KEY,
    source_type     TEXT NOT NULL,
    source_url      TEXT NOT NULL,
    title           TEXT DEFAULT '',
    content_hash    TEXT DEFAULT '',
    ingestion_count INTEGER DEFAULT 0,
    first_ingested  REAL DEFAULT 0,
    last_ingested   REAL DEFAULT 0,
    last_hash       TEXT DEFAULT '',
    repo_name       TEXT DEFAULT '',
    author          TEXT DEFAULT '',
    category        TEXT DEFAULT 'knowledge',
    extra_meta      TEXT DEFAULT '{}'
);
"""

_CREATE_INGESTION_LOG = """
CREATE TABLE IF NOT EXISTS ingestion_log (
    log_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id       TEXT NOT NULL,
    source_type     TEXT NOT NULL,
    source_url      TEXT NOT NULL,
    content_hash    TEXT NOT NULL,
    ingested_at     REAL NOT NULL,
    chunk_count     INTEGER DEFAULT 0,
    status          TEXT DEFAULT 'success',
    error_message   TEXT DEFAULT '',
    memory_record_id TEXT DEFAULT ''
);
"""

_CREATE_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_src_url  ON source_records(source_url);",
    "CREATE INDEX IF NOT EXISTS idx_src_hash ON source_records(content_hash);",
    "CREATE INDEX IF NOT EXISTS idx_log_src  ON ingestion_log(source_id);",
    "CREATE INDEX IF NOT EXISTS idx_log_ts   ON ingestion_log(ingested_at);",
]


# ---------------------------------------------------------------------------
# SOURCE TRACKER
# ---------------------------------------------------------------------------

class SourceTracker:
    """
    Tracks all content ingested by the Nexora learning system.

    Usage
    -----
        tracker = SourceTracker()

        # Before ingesting:
        if tracker.has_been_ingested(url, content_hash):
            return  # Skip — already in memory

        # After ingesting:
        tracker.record_ingestion(
            source_type="github",
            source_url=url,
            content_hash=hash,
            title=title,
            chunk_count=len(chunks),
        )
    """

    def __init__(self, db_path: str = _DB_PATH):

        self._db_path = db_path

        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        self._conn = sqlite3.connect(
            db_path,
            check_same_thread=False,
        )
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")

        self._init_schema()

        print(f"[SourceTracker] Ready — db: {db_path}")

    # ---------------------------------------------------------
    # SCHEMA INIT
    # ---------------------------------------------------------

    def _init_schema(self):
        c = self._conn
        c.execute(_CREATE_SOURCE_RECORDS)
        c.execute(_CREATE_INGESTION_LOG)
        for idx in _CREATE_INDEXES:
            c.execute(idx)
        c.commit()

    # ---------------------------------------------------------
    # SOURCE ID
    # ---------------------------------------------------------

    def _make_source_id(self, source_type: str, source_url: str) -> str:
        """
        Deterministic source ID from (source_type, source_url).
        Stable across runs — same source always produces the same ID.
        """
        key = f"{source_type.lower()}::{source_url.strip()}"
        return hashlib.sha256(key.encode()).hexdigest()[:32]

    # ---------------------------------------------------------
    # HAS BEEN INGESTED
    # ---------------------------------------------------------

    def has_been_ingested(
        self,
        source_url:   str,
        content_hash: str = "",
    ) -> bool:
        """
        Return True if this URL has been ingested before.

        If content_hash is provided, also check whether the content has
        *changed* since the last ingestion.  A changed hash means the
        content is new even if the URL is known.

        Parameters
        ----------
        source_url   : Canonical URL of the source
        content_hash : SHA-256 of current content (optional)

        Returns
        -------
        True  → skip ingestion (already current)
        False → proceed with ingestion
        """
        row = self._conn.execute(
            """
            SELECT last_hash, ingestion_count
            FROM   source_records
            WHERE  source_url = ?
            LIMIT  1
            """,
            (source_url,),
        ).fetchone()

        if row is None:
            return False  # Never seen this URL

        last_hash, _count = row

        # If caller provided a hash, check for content change
        if content_hash and last_hash and content_hash != last_hash:
            return False  # Content changed — treat as new

        return True

    # ---------------------------------------------------------
    # RECORD INGESTION
    # ---------------------------------------------------------

    def record_ingestion(
        self,
        source_type:      str,
        source_url:       str,
        content_hash:     str,
        title:            str  = "",
        chunk_count:      int  = 0,
        status:           str  = "success",
        error_message:    str  = "",
        memory_record_id: str  = "",
        author:           str  = "",
        category:         str  = "knowledge",
        repo_name:        str  = "",
        extra_meta:       dict = None,
    ):
        """
        Record a completed ingestion event.

        Updates source_records (upsert) and appends to ingestion_log.
        Both writes happen in a single transaction for consistency.

        Parameters
        ----------
        source_type      : "github" | "youtube" | "web" | "browser"
        source_url       : Canonical URL
        content_hash     : SHA-256 of normalized content
        title            : Human-readable title
        chunk_count      : Number of text chunks produced
        status           : "success" | "failed" | "skipped"
        error_message    : Error detail if status == "failed"
        memory_record_id : Nexora MemoryRecord ID if successfully indexed
        author           : Author / channel / org
        category         : Nexora category label
        repo_name        : Repository name (GitHub only)
        extra_meta       : JSON-serializable dict for extra provenance
        """
        import json

        source_id  = self._make_source_id(source_type, source_url)
        now        = time.time()
        meta_str   = json.dumps(extra_meta or {})

        with self._conn:

            # Upsert source record
            existing = self._conn.execute(
                "SELECT ingestion_count, first_ingested FROM source_records "
                "WHERE source_id = ?",
                (source_id,),
            ).fetchone()

            if existing:
                first_ingested = existing[1]
                new_count      = existing[0] + 1
                self._conn.execute(
                    """
                    UPDATE source_records
                    SET title           = ?,
                        content_hash    = ?,
                        last_hash       = ?,
                        ingestion_count = ?,
                        last_ingested   = ?,
                        author          = ?,
                        category        = ?,
                        repo_name       = ?,
                        extra_meta      = ?
                    WHERE source_id = ?
                    """,
                    (
                        title, content_hash, content_hash,
                        new_count, now,
                        author, category, repo_name, meta_str,
                        source_id,
                    ),
                )
            else:
                self._conn.execute(
                    """
                    INSERT INTO source_records (
                        source_id, source_type, source_url, title,
                        content_hash, last_hash, ingestion_count,
                        first_ingested, last_ingested,
                        author, category, repo_name, extra_meta
                    ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source_id, source_type, source_url, title,
                        content_hash, content_hash,
                        now, now,
                        author, category, repo_name, meta_str,
                    ),
                )

            # Append ingestion log entry
            self._conn.execute(
                """
                INSERT INTO ingestion_log (
                    source_id, source_type, source_url, content_hash,
                    ingested_at, chunk_count, status, error_message,
                    memory_record_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id, source_type, source_url, content_hash,
                    now, chunk_count, status, error_message,
                    memory_record_id,
                ),
            )

        print(
            f"[SourceTracker] Recorded: "
            f"[{source_type}] {title or source_url[:60]!r}"
        )

    # ---------------------------------------------------------
    # GET SOURCE RECORD
    # ---------------------------------------------------------

    def get_source(self, source_url: str) -> Optional[dict]:
        """
        Retrieve the source record for a URL, or None if not found.
        """
        row = self._conn.execute(
            """
            SELECT source_id, source_type, source_url, title,
                   content_hash, ingestion_count,
                   first_ingested, last_ingested,
                   author, category, repo_name
            FROM   source_records
            WHERE  source_url = ?
            LIMIT  1
            """,
            (source_url,),
        ).fetchone()

        if not row:
            return None

        keys = [
            "source_id", "source_type", "source_url", "title",
            "content_hash", "ingestion_count",
            "first_ingested", "last_ingested",
            "author", "category", "repo_name",
        ]
        return dict(zip(keys, row))

    # ---------------------------------------------------------
    # GET HISTORY FOR SOURCE
    # ---------------------------------------------------------

    def get_ingestion_history(
        self,
        source_url: str,
        limit:      int = 20,
    ) -> list:
        """
        Return the ingestion history for a source URL (newest first).
        """
        rows = self._conn.execute(
            """
            SELECT log_id, ingested_at, chunk_count, status, error_message,
                   memory_record_id
            FROM   ingestion_log
            WHERE  source_url = ?
            ORDER  BY ingested_at DESC
            LIMIT  ?
            """,
            (source_url, limit),
        ).fetchall()

        keys = [
            "log_id", "ingested_at", "chunk_count",
            "status", "error_message", "memory_record_id",
        ]
        return [dict(zip(keys, r)) for r in rows]

    # ---------------------------------------------------------
    # LIST STALE SOURCES
    # ---------------------------------------------------------

    def list_stale_sources(
        self,
        source_type:    str = "",
        freshness_days: int = _DEFAULT_FRESHNESS_DAYS,
    ) -> list:
        """
        Return sources not re-ingested within freshness_days.

        Useful for scheduling periodic re-ingestion of watched repos,
        YouTube channels, or bookmark lists.

        Parameters
        ----------
        source_type    : Filter by type ("github", "youtube", etc.) or "" for all
        freshness_days : Sources older than this are considered stale

        Returns
        -------
        List of source record dicts, ordered oldest-first
        """
        cutoff = time.time() - (freshness_days * 86400)

        query  = """
            SELECT source_id, source_type, source_url, title,
                   last_ingested, ingestion_count
            FROM   source_records
            WHERE  last_ingested < ?
        """
        params: list = [cutoff]

        if source_type:
            query  += " AND source_type = ?"
            params.append(source_type)

        query += " ORDER BY last_ingested ASC"

        rows = self._conn.execute(query, params).fetchall()

        keys = [
            "source_id", "source_type", "source_url", "title",
            "last_ingested", "ingestion_count",
        ]
        return [dict(zip(keys, r)) for r in rows]

    # ---------------------------------------------------------
    # LIST BY TYPE
    # ---------------------------------------------------------

    def list_by_type(
        self,
        source_type: str,
        limit:       int = 100,
    ) -> list:
        """
        Return all source records of a given type, newest first.
        """
        rows = self._conn.execute(
            """
            SELECT source_id, source_type, source_url, title,
                   last_ingested, ingestion_count, author, category
            FROM   source_records
            WHERE  source_type = ?
            ORDER  BY last_ingested DESC
            LIMIT  ?
            """,
            (source_type, limit),
        ).fetchall()

        keys = [
            "source_id", "source_type", "source_url", "title",
            "last_ingested", "ingestion_count", "author", "category",
        ]
        return [dict(zip(keys, r)) for r in rows]

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        """
        Aggregate stats across all tracked sources.
        """
        total = self._conn.execute(
            "SELECT COUNT(*) FROM source_records"
        ).fetchone()[0]

        by_type = self._conn.execute(
            """
            SELECT source_type, COUNT(*) as cnt
            FROM   source_records
            GROUP  BY source_type
            """
        ).fetchall()

        log_total = self._conn.execute(
            "SELECT COUNT(*) FROM ingestion_log"
        ).fetchone()[0]

        return {
            "total_sources":   total,
            "total_ingestions": log_total,
            "by_type":         {row[0]: row[1] for row in by_type},
        }

    # ---------------------------------------------------------
    # CLOSE
    # ---------------------------------------------------------

    def close(self):
        self._conn.close()
