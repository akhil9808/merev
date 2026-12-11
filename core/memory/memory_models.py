"""
Nexora AI OS — Memory / Models
================================
All shared dataclasses, enums, and typed contracts for the Semantic Memory Core.

Design principles:
  - Every model is a plain Python dataclass — no hidden ORM magic.
  - All IDs are deterministic, derived from file_path + mtime hash.
  - Serialisation to/from dict keeps SQLite and ChromaDB compatible.
  - Rollback-safe: no field is silently mutated during reads.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# ENUMS
# ---------------------------------------------------------------------------

class EmbeddingType(str, Enum):
    """Which modality produced this embedding."""
    TEXT  = "text"   # sentence-transformers on plain text / OCR output
    IMAGE = "image"  # CLIP on raw image pixels
    OCR   = "ocr"    # sentence-transformers on PaddleOCR-extracted text


class IndexStatus(str, Enum):
    """Lifecycle of a MemoryRecord inside VectorStore + SQLite."""
    PENDING   = "pending"    # created, not yet embedded
    INDEXED   = "indexed"    # embeddings written to ChromaDB
    STALE     = "stale"      # source file changed — needs re-index
    DUPLICATE = "duplicate"  # flagged by DuplicateDetector
    ERROR     = "error"      # embedding or storage failed


class RelationshipType(str, Enum):
    """Semantic edge types for RelationshipEngine (Phase 2 ready)."""
    SIMILAR_CONTENT  = "similar_content"   # high cosine similarity
    SAME_TRIP        = "same_trip"          # temporal + location cluster
    SAME_PROJECT     = "same_project"       # project_context match
    SAME_ENTITY      = "same_entity"        # shared person / org / location
    SHARED_CONCEPT   = "shared_concept"
    TEMPORAL_CLUSTER = "temporal_cluster"   # within same date window
    NEAR_DUPLICATE   = "near_duplicate"     # perceptual / embedding near-dup
   


# ---------------------------------------------------------------------------
# CORE RECORD
# ---------------------------------------------------------------------------

@dataclass
class MemoryRecord:
    """
    Single file entry in Nexora's Semantic Memory.

    The record_id is the canonical key across ChromaDB collections and SQLite.
    It is always deterministic: sha256(normalised_file_path).

    Fields map directly to what FileAnalysisResult.to_memory_entry() produces
    so the Analyzer → Memory pipeline has zero translation overhead.
    """

    # ── Identity ──────────────────────────────────────────────────────
    record_id:     str = ""          # deterministic sha256 of file_path
    file_path:     str = ""          # absolute, normalised
    file_name:     str = ""
    extension:     str = ""
    file_hash:     str = ""          # sha256 of file bytes (from metadata.py)
    file_size:     int = 0           # bytes

    # ── Provenance ────────────────────────────────────────────────────
    indexed_at:    float = 0.0       # Unix timestamp of last successful index
    modified_at:   float = 0.0       # file mtime at index time
    status:        IndexStatus = IndexStatus.PENDING

    # ── Analysis outputs (from FileAnalysisResult) ───────────────────
    title:         str = ""
    summary:       str = ""
    main_topic:    str = ""
    category:      str = ""
    subcategories: list[str] = field(default_factory=list)
    tags:          list[str] = field(default_factory=list)
    keywords:      list[str] = field(default_factory=list)
    confidence:    float = 0.0

    # ── Entities ──────────────────────────────────────────────────────
    people:        list[str] = field(default_factory=list)
    locations:     list[str] = field(default_factory=list)
    organizations: list[str] = field(default_factory=list)
    date_relevant: str = ""

    # ── Routing ───────────────────────────────────────────────────────
    template_id:      str = ""
    suggested_path:   str = ""
    suggested_filename: str = ""

    # ── OCR ───────────────────────────────────────────────────────────
    ocr_text:       str = ""         # raw OCR output (may be long)
    ocr_confidence: float = 0.0

    # ── Embedding info ────────────────────────────────────────────────
    has_text_embedding:  bool = False
    has_image_embedding: bool = False
    has_ocr_embedding:   bool = False
    embedding_model:     str = ""    # model name used for text/OCR
    image_model:         str = ""    # model name used for image (CLIP)

    # ── Duplicate detection ───────────────────────────────────────────
    phash:             str = ""      # perceptual hash (images only)
    duplicate_of:      str = ""      # record_id of canonical original

    # ── Relationships (populated by RelationshipEngine) ──────────────
    related_record_ids: list[str] = field(default_factory=list)

    # ── Context ───────────────────────────────────────────────────────
    project_context: str = ""
    session_context: str = ""

    # ----------------------------------------------------------------

    @staticmethod
    def make_record_id(file_path: str) -> str:
        """
        Deterministic record ID from normalised absolute path.
        Same file → same ID, regardless of OS or session.
        """
        normalised = os.path.normpath(os.path.abspath(file_path))
        return hashlib.sha256(normalised.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        """Serialise to a flat dict (safe for JSON / SQLite TEXT columns)."""
        import json
        d = {
            "record_id":          self.record_id,
            "file_path":          self.file_path,
            "file_name":          self.file_name,
            "extension":          self.extension,
            "file_hash":          self.file_hash,
            "file_size":          self.file_size,
            "indexed_at":         self.indexed_at,
            "modified_at":        self.modified_at,
            "status":             self.status.value,
            "title":              self.title,
            "summary":            self.summary,
            "main_topic":         self.main_topic,
            "category":           self.category,
            "subcategories":      json.dumps(self.subcategories),
            "tags":               json.dumps(self.tags),
            "keywords":           json.dumps(self.keywords),
            "confidence":         self.confidence,
            "people":             json.dumps(self.people),
            "locations":          json.dumps(self.locations),
            "organizations":      json.dumps(self.organizations),
            "date_relevant":      self.date_relevant,
            "template_id":        self.template_id,
            "suggested_path":     self.suggested_path,
            "suggested_filename": self.suggested_filename,
            "ocr_text":           self.ocr_text,
            "ocr_confidence":     self.ocr_confidence,
            "has_text_embedding": int(self.has_text_embedding),
            "has_image_embedding":int(self.has_image_embedding),
            "has_ocr_embedding":  int(self.has_ocr_embedding),
            "embedding_model":    self.embedding_model,
            "image_model":        self.image_model,
            "phash":              self.phash,
            "duplicate_of":       self.duplicate_of,
            "related_record_ids": json.dumps(self.related_record_ids),
            "project_context":    self.project_context,
            "session_context":    self.session_context,
        }
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "MemoryRecord":
        import json

        def _json_list(val, default=None):
            if isinstance(val, list):
                return val
            if isinstance(val, str) and val:
                try:
                    return json.loads(val)
                except Exception:
                    return default or []
            return default or []

        r = cls()
        r.record_id          = d.get("record_id", "")
        r.file_path          = d.get("file_path", "")
        r.file_name          = d.get("file_name", "")
        r.extension          = d.get("extension", "")
        r.file_hash          = d.get("file_hash", "")
        r.file_size          = int(d.get("file_size", 0))
        r.indexed_at         = float(d.get("indexed_at", 0.0))
        modified_value = d.get("modified_at", 0.0)

        if isinstance(modified_value, str):

            try:
                from datetime import datetime

                modified_value = datetime.fromisoformat(
                    modified_value
                ).timestamp()

            except Exception:
                modified_value = 0.0

        r.modified_at = float(modified_value)
        r.status             = IndexStatus(d.get("status", IndexStatus.PENDING.value))
        r.title              = d.get("title", "")
        r.summary            = d.get("summary", "")
        r.main_topic         = d.get("main_topic", "")
        r.category           = d.get("category", "")
        r.subcategories      = _json_list(d.get("subcategories"))
        r.tags               = _json_list(d.get("tags"))
        r.keywords           = _json_list(d.get("keywords"))
        r.confidence         = float(d.get("confidence", 0.0))
        r.people             = _json_list(d.get("people"))
        r.locations          = _json_list(d.get("locations"))
        r.organizations      = _json_list(d.get("organizations"))
        r.date_relevant      = d.get("date_relevant", "")
        r.template_id        = d.get("template_id", "")
        r.suggested_path     = d.get("suggested_path", "")
        r.suggested_filename = d.get("suggested_filename", "")
        r.ocr_text           = d.get("ocr_text", "")
        r.ocr_confidence     = float(d.get("ocr_confidence", 0.0))
        r.has_text_embedding  = bool(int(d.get("has_text_embedding", 0)))
        r.has_image_embedding = bool(int(d.get("has_image_embedding", 0)))
        r.has_ocr_embedding   = bool(int(d.get("has_ocr_embedding", 0)))
        r.embedding_model    = d.get("embedding_model", "")
        r.image_model        = d.get("image_model", "")
        r.phash              = d.get("phash", "")
        r.duplicate_of       = d.get("duplicate_of", "")
        r.related_record_ids = _json_list(d.get("related_record_ids"))
        r.project_context    = d.get("project_context", "")
        r.session_context    = d.get("session_context", "")
        return r

    def to_chroma_metadata(self) -> dict:
        """
        Flatten to ChromaDB-safe metadata dict.
        ChromaDB only accepts str / int / float / bool per-key.
        Lists are serialised to comma-joined strings.
        """
        def _join(lst: list) -> str:
            return ", ".join(str(x) for x in lst if x)

        return {
            "file_path":       self.file_path,
            "file_name":       self.file_name,
            "extension":       self.extension,
            "file_hash":       self.file_hash,
            "file_size":       self.file_size,
            "category":        self.category,
            "title":           self.title,
            "main_topic":      self.main_topic,
            "tags":            _join(self.tags),
            "keywords":        _join(self.keywords),
            "people":          _join(self.people),
            "locations":       _join(self.locations),
            "organizations":   _join(self.organizations),
            "date_relevant":   self.date_relevant,
            "template_id":     self.template_id,
            "confidence":      self.confidence,
            "ocr_confidence":  self.ocr_confidence,
            "project_context": self.project_context,
            "indexed_at":      self.indexed_at,
            "modified_at":     self.modified_at,
            "status":          self.status.value,
        }


# ---------------------------------------------------------------------------
# SEARCH RESULT
# ---------------------------------------------------------------------------

@dataclass
class SearchResult:
    """A single hit returned by SemanticSearch."""
    record:     MemoryRecord
    score:      float = 0.0          # cosine distance (lower = more similar)
    similarity: float = 0.0          # 1 - score, for human-readable display
    match_type: str = "semantic"     # "semantic" | "metadata" | "hybrid"
    matched_fields: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "record_id":      self.record.record_id,
            "file_path":      self.record.file_path,
            "file_name":      self.record.file_name,
            "category":       self.record.category,
            "title":          self.record.title,
            "summary":        self.record.summary,
            "tags":           self.record.tags,
            "score":          round(self.score, 4),
            "similarity":     round(self.similarity, 4),
            "match_type":     self.match_type,
            "matched_fields": self.matched_fields,
        }


# ---------------------------------------------------------------------------
# RELATIONSHIP
# ---------------------------------------------------------------------------

@dataclass
class Relationship:
    """
    Directed semantic edge between two MemoryRecords.
    Stored in SQLite relationships table; used by RelationshipEngine.
    """
    source_id:        str
    target_id:        str
    relationship_type: RelationshipType
    strength:         float = 0.0    # 0.0–1.0, higher = stronger
    metadata:         dict = field(default_factory=dict)
    created_at:       float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        import json
        return {
            "source_id":         self.source_id,
            "target_id":         self.target_id,
            "relationship_type": self.relationship_type.value,
            "strength":          self.strength,
            "metadata":          json.dumps(self.metadata),
            "created_at":        self.created_at,
        }


# ---------------------------------------------------------------------------
# PIPELINE RESULT
# ---------------------------------------------------------------------------

@dataclass
class MemoryPipelineResult:
    """
    Outcome of a single MemoryPipeline.index_file() call.
    Designed to be logged identically to how self_evolution logs patches.
    """
    file_path:    str = ""
    record_id:    str = ""
    success:      bool = False
    skipped:      bool = False        # file unchanged since last index
    skip_reason:  str = ""
    errors:       list[str] = field(default_factory=list)
    warnings:     list[str] = field(default_factory=list)
    duration_ms:  int = 0
    # Which embeddings were actually written this run
    text_embedded:  bool = False
    image_embedded: bool = False
    ocr_embedded:   bool = False
    duplicate_detected: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()
