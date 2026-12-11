"""
Nexora AI OS — Memory / DuplicateDetector
==========================================
Detects exact and near-duplicate files using a two-stage approach:

Stage 1 — Perceptual hash (pHash)
   Fast O(1) lookup for pixel-level near-duplicates (resized/recompressed images).
   Implemented with imagehash library (MIT license, no cloud).
   Only runs for image files.

Stage 2 — Embedding similarity
   Cosine similarity between ChromaDB text embeddings.
   Catches semantic duplicates: same document, different filename or format
   (e.g. invoice.pdf vs invoice_copy.pdf vs INVOICE_FINAL.pdf).

Duplicate confidence scoring
-----------------------------
    1.00  — identical file hash (byte-for-byte duplicate)
    0.95+ — pHash distance 0 (same pixels, different compression)
    0.85+ — pHash distance ≤ 4 (minor crop/resize)
    0.80+ — embedding similarity ≥ 0.95 (near-identical content)
    0.60+ — embedding similarity ≥ 0.80 (closely related, not identical)

Design rules
------------
* Never auto-deletes files — only flags and reports.
* All detections are logged to SQLite (duplicate_log table).
* pHash stored in MemoryRecord.phash field — recomputed only when stale.
* Embedding similarity uses the existing VectorStore.query() — no extra storage.
"""

from __future__ import annotations
from config import get_data_dir


import os
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Optional

from core.memory.embedding_engine import EmbeddingEngine
from core.memory.memory_models import (
    EmbeddingType,
    IndexStatus,
    MemoryRecord,
)
from core.memory.vector_store import VectorStore


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

_DATA_DIR = str(get_data_dir())

# pHash Hamming distance thresholds
PHASH_EXACT   = 0    # byte-identical pixels (different compression)
PHASH_NEAR    = 8    # visually similar (crop, resize, minor edit)

# Embedding cosine similarity thresholds
EMBED_IDENTICAL = 0.97   # near-identical text
EMBED_SIMILAR   = 0.85   # strongly similar

_IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp",
    ".tiff", ".tif", ".heic", ".gif",
}


# ---------------------------------------------------------------------------
# RESULT MODEL
# ---------------------------------------------------------------------------

@dataclass
class DuplicateMatch:
    """A single duplicate detection result."""
    record_id:        str
    file_path:        str
    duplicate_of_id:  str
    duplicate_of_path: str
    confidence:       float       # 0.0–1.0
    method:           str         # "file_hash" | "phash" | "embedding"
    phash_distance:   int = -1    # Hamming distance (image duplicates only)
    similarity:       float = 0.0 # Embedding cosine similarity

    def is_likely_duplicate(self) -> bool:
        return self.confidence >= 0.80

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class DuplicateReport:
    """Summary of a full duplicate detection scan."""
    total_files:         int = 0
    exact_duplicates:    int = 0
    near_duplicates:     int = 0
    duplicate_groups:    list[list[str]] = field(default_factory=list)
    matches:             list[DuplicateMatch] = field(default_factory=list)
    duration_ms:         int = 0

    def to_dict(self) -> dict:
        return {
            "total_files":      self.total_files,
            "exact_duplicates": self.exact_duplicates,
            "near_duplicates":  self.near_duplicates,
            "match_count":      len(self.matches),
            "duration_ms":      self.duration_ms,
        }


# ---------------------------------------------------------------------------
# DUPLICATE DETECTOR
# ---------------------------------------------------------------------------

class DuplicateDetector:
    """
    Two-stage duplicate detection: pHash (images) + embedding similarity (all).

    Usage
    -----
        detector = DuplicateDetector(db_conn=indexer._conn, vec_store=vec_store)

        # Check single file against the index
        match = detector.check_file(record)

        # Full scan across all indexed files
        report = detector.scan_all(records)
    """

    def __init__(
        self,
        db_conn:          sqlite3.Connection,
        vec_store:        Optional[VectorStore]     = None,
        embedding_engine: Optional[EmbeddingEngine] = None,
    ):
        self._conn   = db_conn
        self._vs     = vec_store        or VectorStore()
        self._engine = embedding_engine or EmbeddingEngine()
        self._init_schema()

    # ------------------------------------------------------------------
    # SCHEMA
    # ------------------------------------------------------------------

    def _init_schema(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS duplicate_log (
                id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id          TEXT NOT NULL,
                file_path          TEXT NOT NULL,
                duplicate_of_id    TEXT NOT NULL,
                duplicate_of_path  TEXT NOT NULL,
                confidence         REAL NOT NULL,
                method             TEXT NOT NULL,
                phash_distance     INTEGER DEFAULT -1,
                similarity         REAL DEFAULT 0.0,
                created_at         REAL NOT NULL
            )
        """)
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_dl_record ON duplicate_log(record_id)"
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def compute_phash(self, image_path: str) -> Optional[str]:
        """
        Compute perceptual hash of an image file.
        Returns a hex string, or None if the file is not an image or
        imagehash is not installed.
        """
        try:
            import imagehash
            from PIL import Image
            img = Image.open(image_path).convert("RGB")
            ph  = imagehash.phash(img)
            return str(ph)
        except ImportError:
            print("[DuplicateDetector] imagehash not installed — pHash disabled")
            return None
        except Exception as e:
            print(f"[DuplicateDetector] phash error for {image_path}: {e}")
            return None

    def check_file(self, record: MemoryRecord) -> Optional[DuplicateMatch]:
        """
        Check whether a single record is a duplicate of something already indexed.

        Returns the best DuplicateMatch found, or None if no duplicate detected.
        Checks in priority order: file_hash → phash → embedding.
        """
        # Stage 0: exact file hash match
        match = self._check_file_hash(record)
        if match:
            return match

        # Stage 1: perceptual hash (images only)
        if record.extension.lower() in _IMAGE_EXTENSIONS and record.phash:
            match = self._check_phash(record)
            if match:
                return match

        # Stage 2: embedding similarity
        match = self._check_embedding_similarity(record)
        if match:
            return match

        return None

    # ---------------------------------------------------------
    # COMPATIBILITY WRAPPER
    # ---------------------------------------------------------

    def check_duplicate(
        self,
        analysis_result,
    ):

        if isinstance(
            analysis_result,
            str
        ):
            return None

        record = getattr(
            analysis_result,
            "record",
            analysis_result
        )

        if not hasattr(
            record,
            "file_hash"
        ):
            return None

        return self.check_file(
            record
        )

    def scan_all(self, records: list[MemoryRecord]) -> DuplicateReport:
        """
        Run duplicate detection across a list of MemoryRecords.
        Builds a DuplicateReport with all detected pairs.
        Groups transitively connected duplicates into clusters.
        """
        t_start = time.perf_counter()
        report  = DuplicateReport(total_files=len(records))

        seen_pairs: set[frozenset] = set()

        for record in records:
            match = self.check_file(record)
            if match is None:
                continue

            pair = frozenset({match.record_id, match.duplicate_of_id})
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)

            if match.method == "file_hash":
                report.exact_duplicates += 1
            else:
                report.near_duplicates += 1

            report.matches.append(match)
            self._log_match(match)

        # Build duplicate groups (union-find style)
        report.duplicate_groups = _cluster_duplicates(report.matches)
        report.duration_ms = int((time.perf_counter() - t_start) * 1000)

        print(
            f"[DuplicateDetector] Scan complete: "
            f"{report.exact_duplicates} exact, "
            f"{report.near_duplicates} near-duplicates "
            f"from {report.total_files} files "
            f"in {report.duration_ms}ms"
        )

        return report

    def get_duplicate_log(self, limit: int = 100) -> list[dict]:
        """Retrieve recent duplicate detection log entries."""
        rows = self._conn.execute(
            "SELECT * FROM duplicate_log ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # DETECTION STAGES
    # ------------------------------------------------------------------

    def _check_file_hash(self, record: MemoryRecord) -> Optional[DuplicateMatch]:
        """Detect byte-for-byte duplicates via SHA-256 file hash."""
        if not record.file_hash:
            return None

        row = self._conn.execute(
            """
            SELECT record_id, file_path FROM memory_records
            WHERE file_hash = ?
              AND record_id != ?
              AND status = 'indexed'
            LIMIT 1
            """,
            (record.file_hash, record.record_id)
        ).fetchone()

        if row is None:
            return None

        return DuplicateMatch(
            record_id=record.record_id,
            file_path=record.file_path,
            duplicate_of_id=row["record_id"],
            duplicate_of_path=row["file_path"],
            confidence=1.0,
            method="file_hash",
        )

    def _check_phash(self, record: MemoryRecord) -> Optional[DuplicateMatch]:
        """Detect visually similar images via pHash Hamming distance."""
        if not record.phash:
            return None

        try:
            import imagehash
            target_hash = imagehash.hex_to_hash(record.phash)
        except Exception:
            return None

        # Fetch all phashes from same-extension records
        rows = self._conn.execute(
            """
            SELECT record_id, file_path, phash FROM memory_records
            WHERE extension = ?
              AND record_id != ?
              AND phash != ''
              AND status = 'indexed'
            """,
            (record.extension.lower(), record.record_id)
        ).fetchall()

        best_match = None
        best_dist  = PHASH_NEAR + 1

        for row in rows:
            try:
                candidate_hash = imagehash.hex_to_hash(row["phash"])
                dist = target_hash - candidate_hash
            except Exception:
                continue

            if dist <= PHASH_NEAR and dist < best_dist:
                best_dist  = dist
                best_match = row

        if best_match is None:
            return None

        # Map pHash distance to confidence score
        if best_dist == PHASH_EXACT:
            confidence = 0.95
        elif best_dist <= 4:
            confidence = 0.90
        else:
            confidence = 0.80 + (PHASH_NEAR - best_dist) / (PHASH_NEAR * 10)

        return DuplicateMatch(
            record_id=record.record_id,
            file_path=record.file_path,
            duplicate_of_id=best_match["record_id"],
            duplicate_of_path=best_match["file_path"],
            confidence=round(confidence, 3),
            method="phash",
            phash_distance=best_dist,
        )

    def _check_embedding_similarity(
        self,
        record: MemoryRecord,
    ) -> Optional[DuplicateMatch]:
        """
        Detect semantic duplicates via cosine similarity of text embeddings.
        Uses VectorStore.query() with a high similarity threshold.
        """
        # Re-embed the record's text document for the query
        from core.memory.memory_indexer import _build_text_document
        text_doc = _build_text_document(record)
        if not text_doc:
            return None

        query_vec = self._engine.embed_text(text_doc)
        if query_vec is None:
            return None

        try:
            hits = self._vs.query(
                query_embedding=query_vec,
                embedding_type=EmbeddingType.TEXT,
                n_results=5,
            )
        except Exception as e:
            print(f"[DuplicateDetector] embedding query error: {e}")
            return None

        for hit in hits:
            rid = hit["id"]
            if rid == record.record_id:
                continue

            distance   = float(hit.get("distance", 2.0))
            similarity = max(0.0, 1.0 - (distance / 2.0))

            if similarity >= EMBED_IDENTICAL:
                confidence = 0.92
            elif similarity >= EMBED_SIMILAR:
                confidence = 0.70 + (similarity - EMBED_SIMILAR) * 1.4
            else:
                continue   # below threshold

            return DuplicateMatch(
                record_id=record.record_id,
                file_path=record.file_path,
                duplicate_of_id=rid,
                duplicate_of_path=hit.get("metadata", {}).get("file_path", ""),
                confidence=round(confidence, 3),
                method="embedding",
                similarity=similarity,
            )

        return None

    # ------------------------------------------------------------------
    # PERSISTENCE
    # ------------------------------------------------------------------

    def _log_match(self, match: DuplicateMatch):
        self._conn.execute(
            """
            INSERT OR IGNORE INTO duplicate_log
                (record_id, file_path, duplicate_of_id, duplicate_of_path,
                 confidence, method, phash_distance, similarity, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                match.record_id,
                match.file_path,
                match.duplicate_of_id,
                match.duplicate_of_path,
                match.confidence,
                match.method,
                match.phash_distance,
                match.similarity,
                time.time(),
            )
        )
        self._conn.commit()


# ---------------------------------------------------------------------------
# DUPLICATE CLUSTERING
# ---------------------------------------------------------------------------

def _cluster_duplicates(matches: list[DuplicateMatch]) -> list[list[str]]:
    """
    Group duplicate pairs into transitive clusters using union-find.

    Example: A dup of B, B dup of C  →  [A, B, C] one cluster.
    """
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        if parent[x] != x:
            parent[x] = find(parent[x])
        return parent[x]

    def union(a: str, b: str):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for match in matches:
        union(match.record_id, match.duplicate_of_id)

    groups: dict[str, list[str]] = {}
    for node in parent:
        root = find(node)
        groups.setdefault(root, []).append(node)

    return [g for g in groups.values() if len(g) > 1]
