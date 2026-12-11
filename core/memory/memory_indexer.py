"""
Nexora AI OS — Memory / MemoryIndexer
=======================================
Translates FileAnalysisResult + OCRResult into MemoryRecords and writes them
to both SQLite (structured metadata) and ChromaDB (embeddings).

Pipeline per file
-----------------
1. Build MemoryRecord from FileAnalysisResult fields
2. Store / update record in SQLite (nexora_memory.db)
3. Produce text embedding  ← title + summary + tags + keywords
4. Produce image embedding ← raw pixels (CLIP) for image files
5. Produce OCR embeddings  ← chunked OCR text if available
6. Write all embeddings to VectorStore
7. Update record status to INDEXED

Staleness detection
-------------------
The indexer computes a compound change key from (file_hash, mtime).  If the
key matches the stored record the file is skipped — this makes incremental
indexing cheap (O(1) SQLite lookup, no re-embedding).

Rollback safety
---------------
SQLite is written atomically with transactions.  If any step fails after the
SQLite write the record status is set to IndexStatus.ERROR so the pipeline can
retry cleanly on the next run.

Recursive indexing prevention
------------------------------
The indexer tracks in-progress record IDs in a per-process set to prevent
recursive loops if somehow the same file is queued twice concurrently.
"""

from __future__ import annotations

import hashlib
from config import get_data_dir
from config import get_config
import os
import sqlite3
import time
from typing import Optional

from core.memory.embedding_engine import EmbeddingEngine
from core.memory.memory_models import (
    EmbeddingType,
    IndexStatus,
    MemoryRecord,
    MemoryPipelineResult,
)
from core.memory.vector_store import VectorStore


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

_DATA_DIR   = str(get_data_dir())
_DB_PATH    = os.path.join(_DATA_DIR, "nexora_memory.db")

# Extensions that should receive a CLIP image embedding
_IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp",
    ".tiff", ".tif", ".heic", ".gif",
}

# Minimum OCR text length worth embedding (avoids noise from empty scans)
_MIN_OCR_TEXT_LEN = get_config().memory.min_ocr_text_len


# ---------------------------------------------------------------------------
# SQLITE SCHEMA
# ---------------------------------------------------------------------------

_CREATE_RECORDS_TABLE = """
CREATE TABLE IF NOT EXISTS memory_records (
    record_id           TEXT PRIMARY KEY,
    file_path           TEXT NOT NULL,
    file_name           TEXT,
    extension           TEXT,
    file_hash           TEXT,
    file_size           INTEGER DEFAULT 0,
    indexed_at          REAL DEFAULT 0,
    modified_at         REAL DEFAULT 0,
    status              TEXT DEFAULT 'pending',
    title               TEXT DEFAULT '',
    summary             TEXT DEFAULT '',
    main_topic          TEXT DEFAULT '',
    category            TEXT DEFAULT '',
    subcategories       TEXT DEFAULT '[]',
    tags                TEXT DEFAULT '[]',
    keywords            TEXT DEFAULT '[]',
    confidence          REAL DEFAULT 0.0,
    people              TEXT DEFAULT '[]',
    locations           TEXT DEFAULT '[]',
    organizations       TEXT DEFAULT '[]',
    date_relevant       TEXT DEFAULT '',
    template_id         TEXT DEFAULT '',
    suggested_path      TEXT DEFAULT '',
    suggested_filename  TEXT DEFAULT '',
    ocr_text            TEXT DEFAULT '',
    ocr_confidence      REAL DEFAULT 0.0,
    has_text_embedding  INTEGER DEFAULT 0,
    has_image_embedding INTEGER DEFAULT 0,
    has_ocr_embedding   INTEGER DEFAULT 0,
    embedding_model     TEXT DEFAULT '',
    image_model         TEXT DEFAULT '',
    phash               TEXT DEFAULT '',
    duplicate_of        TEXT DEFAULT '',
    related_record_ids  TEXT DEFAULT '[]',
    project_context     TEXT DEFAULT '',
    session_context     TEXT DEFAULT ''
)
"""

_CREATE_INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_mr_file_path  ON memory_records(file_path)",
    "CREATE INDEX IF NOT EXISTS idx_mr_category   ON memory_records(category)",
    "CREATE INDEX IF NOT EXISTS idx_mr_status     ON memory_records(status)",
    "CREATE INDEX IF NOT EXISTS idx_mr_template   ON memory_records(template_id)",
    "CREATE INDEX IF NOT EXISTS idx_mr_file_hash  ON memory_records(file_hash)",
    "CREATE INDEX IF NOT EXISTS idx_mr_modified   ON memory_records(modified_at)",
]

_CREATE_INDEX_LOG_TABLE = """
CREATE TABLE IF NOT EXISTS index_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id   TEXT NOT NULL,
    file_path   TEXT NOT NULL,
    event       TEXT NOT NULL,   -- 'indexed' | 'skipped' | 'error' | 'deleted'
    details     TEXT DEFAULT '',
    created_at  REAL NOT NULL
)
"""


# ---------------------------------------------------------------------------
# MEMORY INDEXER
# ---------------------------------------------------------------------------

class MemoryIndexer:
    """
    Converts analysis results to MemoryRecords and persists them.

    The indexer owns the SQLite connection and delegates embedding storage
    to VectorStore.  It holds no long-running background threads — all
    work is synchronous and deterministic.
    """

    def __init__(
        self,
        db_path:        str             = _DB_PATH,
        embedding_engine: Optional[EmbeddingEngine] = None,
        vector_store:     Optional[VectorStore]     = None,
    ):
        self._db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        self._emb_engine = embedding_engine or EmbeddingEngine()
        self._vec_store  = vector_store     or VectorStore()

        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

        # In-process guard against recursive indexing
        self._in_progress: set[str] = set()

        print(f"[MemoryIndexer] Ready. DB: {db_path}")

    # ------------------------------------------------------------------
    # SCHEMA INIT
    # ------------------------------------------------------------------

    def _init_schema(self):
        cur = self._conn.cursor()
        cur.execute(_CREATE_RECORDS_TABLE)
        for stmt in _CREATE_INDEX_STATEMENTS:
            cur.execute(stmt)
        cur.execute(_CREATE_INDEX_LOG_TABLE)
        self._conn.commit()

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def index_from_analysis(
        self,
        analysis_result,          # FileAnalysisResult (duck-typed to avoid circular import)
        ocr_text:       str = "", # Optional pre-extracted OCR text
        ocr_confidence: float = 0.0,
    ) -> MemoryPipelineResult:
        """
        Index a file using the structured output of FileAnalyzer.analyze().

        Parameters
        ----------
        analysis_result : FileAnalysisResult instance
        ocr_text        : OCR text already extracted (e.g. by OCREngine)
        ocr_confidence  : mean OCR confidence

        Returns
        -------
        MemoryPipelineResult with success/skip/error details
        """
        t_start = time.perf_counter()

        meta      = analysis_result.file_metadata
        file_path = meta.file_path if meta else ""

        result = MemoryPipelineResult(file_path=file_path)

        if not file_path:
            result.errors.append("No file_path in analysis result")
            return result

        # ── Build record ──────────────────────────────────────────────
        record = self._build_record(analysis_result, ocr_text, ocr_confidence)
        result.record_id = record.record_id

        # ── Staleness check ───────────────────────────────────────────
        existing = self._load_record(record.record_id)
        if existing and _is_unchanged(existing, record):
            result.skipped    = True
            result.skip_reason = "file unchanged since last index"
            result.success    = True
            result.duration_ms = _elapsed_ms(t_start)
            return result

        # ── Recursive guard ───────────────────────────────────────────
        if record.record_id in self._in_progress:
            result.skipped     = True
            result.skip_reason = "recursive indexing guard triggered"
            result.success     = True
            return result
        self._in_progress.add(record.record_id)

        try:
            # ── Persist record (status=PENDING) ───────────────────────
            self._upsert_record(record)

            # ── Text embedding ────────────────────────────────────────
            text_doc = _build_text_document(record)
            text_vec = self._emb_engine.embed_text(text_doc)

            if text_vec is not None:
                self._vec_store.add(
                    record_id=record.record_id,
                    embedding=text_vec,
                    metadata=record.to_chroma_metadata(),
                    embedding_type=EmbeddingType.TEXT,
                    document_text=text_doc,
                )
                record.has_text_embedding = True
                record.embedding_model    = "all-MiniLM-L6-v2"
                result.text_embedded      = True
            else:
                result.warnings.append("Text embedding returned None")

            # ── Image embedding ───────────────────────────────────────
            if (
                os.path.exists(file_path)
                and record.extension.lower() in _IMAGE_EXTENSIONS
            ):
                img_vec = self._emb_engine.embed_image(file_path)
                if img_vec is not None:
                    self._vec_store.add(
                        record_id=record.record_id,
                        embedding=img_vec,
                        metadata=record.to_chroma_metadata(),
                        embedding_type=EmbeddingType.IMAGE,
                        document_text=record.file_name,
                    )
                    record.has_image_embedding = True
                    record.image_model         = "clip-ViT-B-32"
                    result.image_embedded      = True
                else:
                    result.warnings.append("Image embedding returned None")

            # ── OCR embedding ─────────────────────────────────────────
            if ocr_text and len(ocr_text.strip()) >= _MIN_OCR_TEXT_LEN:
                chunk_vecs = self._emb_engine.embed_text_chunks(ocr_text)
                if chunk_vecs:
                    chunk_meta = {
                        **record.to_chroma_metadata(),
                        "record_id": record.record_id,  # parent reference
                    }
                    for chunk_id, chunk_vec in chunk_vecs:
                        chunk_text_preview = ocr_text[:200]
                        self._vec_store.add_ocr_chunk(
                            chunk_id=f"{record.record_id}_{chunk_id[:16]}",
                            embedding=chunk_vec,
                            metadata=chunk_meta,
                            document_text=chunk_text_preview,
                        )
                    record.has_ocr_embedding = True
                    result.ocr_embedded      = True
                else:
                    result.warnings.append("OCR chunk embedding returned empty list")

            # ── Finalise record ───────────────────────────────────────
            record.status     = IndexStatus.INDEXED
            record.indexed_at = time.time()
            self._upsert_record(record)
            self._log_event(record.record_id, file_path, "indexed")

            result.success     = True
            result.duration_ms = _elapsed_ms(t_start)

            print(
                f"[MemoryIndexer] Indexed: {record.file_name} "
                f"(cat={record.category}, "
                f"text={'✓' if result.text_embedded else '✗'}, "
                f"img={'✓' if result.image_embedded else '✗'}, "
                f"ocr={'✓' if result.ocr_embedded else '✗'})"
            )

        except Exception as e:
            record.status = IndexStatus.ERROR
            self._upsert_record(record)
            self._log_event(record.record_id, file_path, "error", str(e))
            result.errors.append(str(e))
            result.duration_ms = _elapsed_ms(t_start)

        finally:
            self._in_progress.discard(record.record_id)

        return result

    def mark_stale(self, file_path: str):
        """
        Mark a record as stale when the source file has been modified.
        Called by file-system watchers or before re-analysis.
        """
        record_id = MemoryRecord.make_record_id(file_path)
        self._conn.execute(
            "UPDATE memory_records SET status = ? WHERE record_id = ?",
            (IndexStatus.STALE.value, record_id)
        )
        self._conn.commit()

    def delete_record(self, file_path: str):
        """
        Remove a file's memory record from SQLite and all ChromaDB collections.
        Safe to call even if the record doesn't exist.
        """
        record_id = MemoryRecord.make_record_id(file_path)
        self._conn.execute(
            "DELETE FROM memory_records WHERE record_id = ?",
            (record_id,)
        )
        self._conn.commit()
        self._vec_store.delete(record_id)
        self._log_event(record_id, file_path, "deleted")
        print(f"[MemoryIndexer] Deleted record: {os.path.basename(file_path)}")

    def get_record(self, file_path: str) -> Optional[MemoryRecord]:
        """Fetch a MemoryRecord by file path from SQLite."""
        record_id = MemoryRecord.make_record_id(file_path)
        return self._load_record(record_id)

    def get_record_by_id(self, record_id: str) -> Optional[MemoryRecord]:
        """Fetch a MemoryRecord by its deterministic ID from SQLite."""
        return self._load_record(record_id)

    def list_records(
        self,
        category:   Optional[str] = None,
        status:     Optional[IndexStatus] = None,
        limit:      int = 100,
        offset:     int = 0,
    ) -> list[MemoryRecord]:
        """
        Paginated listing of MemoryRecords with optional filters.
        Useful for admin inspection and incremental re-indexing.
        """
        conditions = []
        params: list = []

        if category:
            conditions.append("category = ?")
            params.append(category)
        if status:
            conditions.append("status = ?")
            params.append(status.value)

        where_clause = (
            "WHERE " + " AND ".join(conditions)
            if conditions else ""
        )
        params += [limit, offset]

        rows = self._conn.execute(
            f"""
            SELECT * FROM memory_records
            {where_clause}
            ORDER BY indexed_at DESC
            LIMIT ? OFFSET ?
            """,
            params,
        ).fetchall()

        return [MemoryRecord.from_dict(dict(row)) for row in rows]

    def count_records(self, status: Optional[IndexStatus] = None) -> int:
        """Count total indexed records, optionally filtered by status."""
        if status:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM memory_records WHERE status = ?",
                (status.value,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM memory_records"
            ).fetchone()
        return row[0] if row else 0

    def close(self):
        self._conn.close()
        self._emb_engine.close()

    # ------------------------------------------------------------------
    # PRIVATE HELPERS
    # ------------------------------------------------------------------

    def index_knowledge(self, entry: dict) -> MemoryPipelineResult:
        """
        Project one governed learning entry into the canonical semantic
        memory index.

        This is intentionally separate from index_from_analysis(): governed
        learning is semantic knowledge, not a physical file-analysis result.

        The KnowledgeStore remains the source of truth and governance
        boundary. This method only creates the retrieval projection used by
        SemanticSearch.
        """
        t_start = time.perf_counter()
        result = MemoryPipelineResult()

        if not isinstance(entry, dict):
            result.errors.append("Knowledge entry must be a dict")
            result.duration_ms = _elapsed_ms(t_start)
            return result

        claim = str(
            entry.get("claim")
            or entry.get("lesson")
            or ""
        ).strip()

        lesson = str(
            entry.get("lesson")
            or entry.get("claim")
            or ""
        ).strip()

        if not claim:
            result.errors.append(
                "Knowledge entry has no claim/lesson"
            )
            result.duration_ms = _elapsed_ms(t_start)
            return result

        candidate_id = str(
            entry.get("candidate_id")
            or entry.get("content_fingerprint")
            or hashlib.sha256(
                claim.encode("utf-8")
            ).hexdigest()
        ).strip()

        virtual_path = f"knowledge://{candidate_id}"

        record_id = hashlib.sha256(
            virtual_path.encode("utf-8")
        ).hexdigest()

        result.record_id = record_id
        result.file_path = virtual_path

        existing = self._load_record(record_id)

        existing_fingerprint = (
            existing.file_hash
            if existing is not None
            else ""
        )

        fingerprint = str(
            entry.get("content_fingerprint")
            or hashlib.sha256(
                claim.encode("utf-8")
            ).hexdigest()
        ).strip()

        if (
            existing is not None
            and existing_fingerprint == fingerprint
            and existing.status == IndexStatus.INDEXED
        ):
            result.success = True
            result.skipped = True
            result.skip_reason = (
                "governed knowledge already indexed"
            )
            result.duration_ms = _elapsed_ms(t_start)
            return result

        goal = str(
            entry.get("goal")
            or ""
        ).strip()

        source_url = str(
            entry.get("source_url")
            or ""
        ).strip()

        source_locator = str(
            entry.get("source_locator")
            or ""
        ).strip()

        provenance = entry.get("provenance") or {}

        evidence = entry.get("evidence") or []

        evidence_text_parts = []

        if isinstance(evidence, list):
            for item in evidence:
                if isinstance(item, dict):
                    text = (
                        item.get("text")
                        or item.get("claim")
                        or item.get("lesson")
                        or ""
                    )
                else:
                    text = str(item)

                text = str(text).strip()

                if text:
                    evidence_text_parts.append(text)

        summary = str(
            entry.get("summary")
            or lesson
            or claim
        ).strip()

        document_parts = [
            summary,
            claim,
            lesson,
            goal,
            source_url,
            source_locator,
        ]

        document_parts.extend(
            evidence_text_parts
        )

        document_text = "\n".join(
            part for part in document_parts
            if part
        ).strip()

        raw_confidence = entry.get("confidence")

        if raw_confidence is None:
            raw_confidence = entry.get(
                "confidence_score",
                0.0
            )

        try:
            confidence = float(raw_confidence)
        except (TypeError, ValueError):
            confidence = 0.0

        if confidence > 1.0:
            confidence /= 100.0

        confidence = max(
            0.0,
            min(
                1.0,
                confidence
            )
        )

        tags = entry.get("tags")

        if not isinstance(tags, list):
            tags = [
                "knowledge",
                "governed-learning",
                "semantic",
            ]
        else:
            tags = list(tags)

        keywords = entry.get("keywords")

        if not isinstance(keywords, list):
            keywords = [
                "knowledge",
                "learning",
                "semantic",
                "retrieval",
            ]
        else:
            keywords = list(keywords)

        people = entry.get("people")
        locations = entry.get("locations")
        organizations = entry.get("organizations")

        if not isinstance(people, list):
            people = []

        if not isinstance(locations, list):
            locations = []

        if not isinstance(organizations, list):
            organizations = []

        category = str(
            entry.get("category")
            or "knowledge"
        )

        main_topic = str(
            entry.get("main_topic")
            or "governed learning"
        )

        title = str(
            entry.get("title")
            or claim[:160]
        ).strip()


        # Put the record into ERROR state first. SemanticSearch explicitly
        # excludes ERROR records, so a partial projection cannot become
        # visible if embedding/vector persistence fails.
        record = MemoryRecord(
            record_id=record_id,
            file_path=virtual_path,
            file_name=f"knowledge_{candidate_id[:32]}",
            extension=".knowledge",
            file_hash=fingerprint,
            file_size=len(
                document_text.encode("utf-8")
            ),
            indexed_at=time.time(),
            modified_at=0.0,
            status=IndexStatus.ERROR,
            title=title,
            summary=summary,
            main_topic=main_topic,
            category=category,
            tags=tags,
            keywords=keywords,
            confidence=confidence,
            people=people,
            locations=locations,
            organizations=organizations,
            project_context=str(
                provenance.get("source_url")
                or source_url
                or "governed-learning"
            ),
            session_context="governed-learning",
        )

        try:
            self._upsert_record(record)

            text_vec = self._emb_engine.embed_text(
                document_text
            )

            if text_vec is None:
                raise RuntimeError(
                    "EmbeddingEngine returned None for governed knowledge"
                )

            self._vec_store.add(
                record_id=record.record_id,
                embedding=text_vec,
                metadata=record.to_chroma_metadata(),
                embedding_type=EmbeddingType.TEXT,
                document_text=document_text,
            )

            record.has_text_embedding = True
            record.embedding_model = "all-MiniLM-L6-v2"
            record.status = IndexStatus.INDEXED
            record.indexed_at = time.time()

            self._upsert_record(record)

            self._log_event(
                record.record_id,
                record.file_path,
                "indexed",
                "governed knowledge projection",
            )

            result.success = True
            result.text_embedded = True
            result.duration_ms = _elapsed_ms(t_start)

            print(
                f"[MemoryIndexer] Indexed governed knowledge: "
                f"{record.record_id[:16]}..."
            )

            return result

        except Exception as exc:
            record.status = IndexStatus.ERROR

            try:
                self._upsert_record(record)
                self._log_event(
                    record.record_id,
                    record.file_path,
                    "error",
                    f"governed knowledge projection: {exc}",
                )
            except Exception as persist_exc:
                result.errors.append(
                    f"Projection failure: {exc}; "
                    f"error-state persistence failure: {persist_exc}"
                )

            result.errors.append(str(exc))
            result.duration_ms = _elapsed_ms(t_start)

            print(
                f"[MemoryIndexer] Governed knowledge projection failed: "
                f"{exc}"
            )

            return result

    def _build_record(
        self,
        analysis_result,
        ocr_text: str,
        ocr_confidence: float,
    ) -> MemoryRecord:
        """Construct a MemoryRecord from a FileAnalysisResult."""
        meta = analysis_result.file_metadata
        fp   = meta.file_path if meta else ""

        r = MemoryRecord()
        r.record_id    = MemoryRecord.make_record_id(fp)
        r.file_path    = fp
        r.file_name    = meta.file_name    if meta else os.path.basename(fp)
        r.extension    = meta.extension    if meta else os.path.splitext(fp)[1]
        r.file_hash    = meta.file_hash    if meta else ""
        r.file_size    = meta.file_size    if meta else 0
        r.modified_at  = meta.modified_at if meta else 0.0

        # Analysis outputs
        r.title           = analysis_result.title or ""
        r.summary         = analysis_result.summary or ""
        r.main_topic      = analysis_result.main_topic or ""
        r.category        = analysis_result.category or ""
        r.subcategories   = list(analysis_result.subcategories or [])
        r.tags            = list(analysis_result.tags or [])
        r.keywords        = list(analysis_result.keywords or [])
        r.confidence      = float(analysis_result.confidence or 0.0)
        r.people          = list(analysis_result.people or [])
        r.locations       = list(analysis_result.locations or [])
        r.organizations   = list(analysis_result.organizations or [])
        r.date_relevant   = analysis_result.date_relevant or ""
        r.template_id     = analysis_result.selected_template_id or ""
        r.suggested_path  = analysis_result.suggested_path or ""
        r.suggested_filename = analysis_result.suggested_filename or ""
        r.project_context = analysis_result.project_context or ""
        r.session_context = analysis_result.session_context or ""

        # OCR
        r.ocr_text        = ocr_text or ""
        r.ocr_confidence  = float(ocr_confidence or 0.0)

        r.status          = IndexStatus.PENDING
        r.indexed_at      = time.time()

        return r

    def _upsert_record(self, record: MemoryRecord):
        """Write a MemoryRecord to SQLite atomically."""
        d = record.to_dict()
        columns = ", ".join(d.keys())
        placeholders = ", ".join(["?"] * len(d))
        
        # ----------------------------------------------------------
        # SQLITE SAFE SERIALIZATION
        # ----------------------------------------------------------

        import json

        values = []

        for value in d.values():

            if isinstance(value, list):

                values.append(
                    json.dumps(value)
                )

            elif hasattr(value, "value"):

                # Enum support
                values.append(value.value)

            else:

                values.append(value)

        self._conn.execute(
            f"""
            INSERT OR REPLACE INTO memory_records ({columns})
            VALUES ({placeholders})
            """,
            values,
        )
        self._conn.commit()

    def _load_record(self, record_id: str) -> Optional[MemoryRecord]:
        row = self._conn.execute(
            "SELECT * FROM memory_records WHERE record_id = ?",
            (record_id,)
        ).fetchone()
        if row is None:
            return None
        return MemoryRecord.from_dict(dict(row))

    def _log_event(
        self,
        record_id: str,
        file_path: str,
        event:     str,
        details:   str = "",
    ):
        self._conn.execute(
            """
            INSERT INTO index_log (record_id, file_path, event, details, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (record_id, file_path, event, details, time.time())
        )
        self._conn.commit()


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _build_text_document(record: MemoryRecord) -> str:
    """
    Construct the text string that gets embedded for semantic retrieval.

    Format: "<category> <title> <main_topic> <summary> <tags> <keywords>"

    Including the category and tags first biases retrieval toward the most
    semantically stable signals.  Summary last means it contributes only if
    the other fields don't already saturate the similarity score.
    """
    parts = []
    if record.category:
        parts.append(record.category)
    # ----------------------------------------------------------
    # SEMANTIC CATEGORY REINFORCEMENT
    # ----------------------------------------------------------

    if record.category == "identity":

        parts.append(
            "identity passport aadhaar pan card "
            "driver license identification document"
        )

    elif record.category == "finance":

        parts.append(
            "finance bank statement invoice payment "
            "transaction account receipt salary"
        )

    elif record.category == "travel":

        parts.append(
            "travel flight boarding pass airline "
            "trip vacation hotel ticket"
        )

    elif record.category == "medical":

        parts.append(
            "medical prescription healthcare "
            "medicine doctor patient hospital"
        )

    elif record.category == "personal":

        parts.append(
            "personal memories photos notes "
            "journal music movie"
        )
    if record.title:
        parts.append(record.title)
    if record.main_topic:
        parts.append(record.main_topic)
    if record.tags:

        safe_tags = [
            str(x)
            for x in record.tags
            if x is not None
        ]

        parts.append(
            " ".join(safe_tags)
        )

    if record.keywords:

        safe_keywords = [
            str(x)
            for x in record.keywords
            if x is not None
        ]

        parts.append(
            " ".join(safe_keywords)
        )
    if record.summary:
        parts.append(record.summary[:500])  # cap to avoid token overflow
    if record.people:

        safe_people = [
            str(x)
            for x in record.people
            if x is not None
        ]

        parts.append(
            " ".join(safe_people)
        )

    if record.locations:

        safe_locations = [
            str(x)
            for x in record.locations
            if x is not None
        ]

        parts.append(
            " ".join(safe_locations)
        )

    if record.organizations:

        safe_orgs = [
            str(x)
            for x in record.organizations
            if x is not None
        ]

        parts.append(
            " ".join(safe_orgs)
        )
    # ----------------------------------------------------------
    # OCR BOOSTING
    # ----------------------------------------------------------

    if record.ocr_text:

        clean_ocr = record.ocr_text[:3000]

        parts.append("OCR CONTENT")
        parts.append(clean_ocr)
        parts.append(clean_ocr)
    return " ".join(p for p in parts if p)


def _is_unchanged(existing: MemoryRecord, new: MemoryRecord) -> bool:
    """True if the file content and analysis are identical to the stored record."""
    return (
        existing.status    == IndexStatus.INDEXED
        and existing.file_hash == new.file_hash
        and existing.modified_at == new.modified_at
    )


def _elapsed_ms(t_start: float) -> int:
    return int((time.perf_counter() - t_start) * 1000)
