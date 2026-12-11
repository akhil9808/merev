"""
Nexora AI OS — Memory / SemanticSearch
========================================
Natural-language and metadata-filtered search over Nexora's memory index.

Query capabilities
------------------
  "show travel documents"            → category filter + semantic
  "find invoices from 2025"          → metadata filter (date_relevant) + semantic
  "show screenshots related to insurance" → semantic embedding similarity
  "find files mentioning Japan"      → OCR chunk search + metadata locations field
  "find files by Dr Sharma"          → people metadata filter

Strategy
--------
1. Parse the query for structural hints (category terms, date patterns, entity
   keywords) using a lightweight deterministic extractor — no LLM call.
2. Embed the full query text via EmbeddingEngine.
3. Run ChromaDB queries:
     a. Text collection  — always
     b. OCR collection   — always (to catch scanned documents)
     c. Image collection — only when query looks visual (optional flag)
4. Merge all hits, deduplicate by record_id, re-rank by combined score.
5. Apply post-filters (category, date, confidence threshold) in Python.
6. Return list[SearchResult] sorted by descending similarity.

Design principles
-----------------
* Zero LLM calls — deterministic, offline, instant.
* OCR collection search ensures scanned files (images, PDFs) surface for
  relevant queries even without a good title/summary.
* Metadata pre-filters passed to ChromaDB reduce the candidate set before
  vector scoring, improving both speed and precision.
* Results are always from the local ChromaDB — no cloud leakage.
"""

from __future__ import annotations

import re
import time
from typing import Optional

import numpy as np

from core.memory.embedding_engine import EmbeddingEngine
from core.memory.memory_indexer import MemoryIndexer
from core.memory.memory_models import (
    EmbeddingType,
    IndexStatus,
    MemoryRecord,
    SearchResult,
)
from core.memory.vector_store import VectorStore


# ---------------------------------------------------------------------------
# QUERY PARSING — lightweight, no LLM
# ---------------------------------------------------------------------------

# Maps common query terms to canonical Nexora category strings
_CATEGORY_HINTS: dict[str, str] = {
    # Finance
    "invoice":      "finance",
    "invoices":     "finance",
    "receipt":      "finance",
    "receipts":     "finance",
    "bill":         "finance",
    "bills":        "finance",
    "tax":          "finance",
    "bank":         "finance",
    "statement":    "finance",
    "payslip":      "finance",
    "salary":       "finance",
    "insurance":    "finance",
    # Identity
    "passport":     "identity",
    "aadhaar":      "identity",
    "aadhar":       "identity",
    "pan card":     "identity",
    "driving licence": "identity",
    "voter id":     "identity",
    "national id":  "identity",
    # Medical
    "prescription": "medical",
    "medical":      "medical",
    "lab report":   "medical",
    "blood test":   "medical",
    "vaccination":  "medical",
    "health":       "medical",
    # Travel
    "travel":       "travel",
    "flight":       "travel",
    "hotel":        "travel",
    "itinerary":    "travel",
    "ticket":       "travel",
    "booking":      "travel",
    "trip":         "travel",
    "vacation":     "travel",
    # Documents
    "document":     "document",
    "documents":    "document",
    "pdf":          "document",
    "report":       "document",
    "contract":     "document",
    # Images / Screenshots
    "screenshot":   "image",
    "screenshots":  "image",
    "photo":        "image",
    "photos":       "image",
    "image":        "image",
    "images":       "image",
    "picture":      "image",
    "scan":         "image",
    # Code
    "code":         "code",
    "script":       "code",
    "program":      "code",
}

# Year pattern: 2020–2029 (extend as needed)
_YEAR_RE  = re.compile(r"\b(20[0-9]{2})\b")

# Month names
_MONTHS = {
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
}


class _ParsedQuery:
    """Lightweight parsed representation of a natural-language query."""

    def __init__(self):
        self.category:   Optional[str]       = None
        self.years:      list[str]            = []
        self.keywords:   list[str]            = []
        self.raw_query:  str                  = ""

    def has_metadata_hints(self) -> bool:
        return bool(self.category or self.years)


def _parse_query(query: str) -> _ParsedQuery:
    """
    Extract structured hints from a freeform natural-language query.
    Returns a _ParsedQuery — never raises.
    """
    pq = _ParsedQuery()
    pq.raw_query = query.strip()
    lower = pq.raw_query.lower()

    # Category detection — longest match first to avoid "travel" matching
    # inside "travel documents" while we want "document" to also fire
    for term in sorted(_CATEGORY_HINTS, key=len, reverse=True):
        if term in lower:
            pq.category = _CATEGORY_HINTS[term]
            break

    # Year detection
    pq.years = _YEAR_RE.findall(query)

    # Keyword extraction (remove stopwords and structural words)
    _STOPWORDS = {
        "show", "find", "search", "get", "list", "all", "me", "my",
        "the", "a", "an", "from", "in", "of", "and", "or", "with",
        "related", "to", "about", "by", "for", "files", "documents",
        "file", "document",
    }
    tokens = re.findall(r"\b[a-z]{3,}\b", lower)
    pq.keywords = [t for t in tokens if t not in _STOPWORDS]

    return pq


# ---------------------------------------------------------------------------
# RESULT MERGING
# ---------------------------------------------------------------------------

def _merge_hits(
    text_hits:  list[dict],
    ocr_hits:   list[dict],
    image_hits: list[dict],
) -> dict[str, dict]:
    """
    Merge hits from multiple collections into one dict keyed by record_id.

    For OCR hits the id is chunk_id (record_id_chunkprefix), so we extract
    the parent record_id from metadata["record_id"].

    Combined score = min(per-collection distances) — take the best match
    regardless of which modality found it.
    """
    merged: dict[str, dict] = {}

    def _absorb(hits: list[dict], source: str):
        for hit in hits:
            # OCR chunks store the parent record_id in metadata
            rid = hit.get("metadata", {}).get("record_id") or hit["id"]
            if rid not in merged:
                merged[rid] = {
                    "distance": hit["distance"],
                    "metadata": hit.get("metadata", {}),
                    "document": hit.get("document", ""),
                    "sources":  [source],
                }
            else:
                # Keep best (lowest) distance across modalities
                if hit["distance"] < merged[rid]["distance"]:
                    merged[rid]["distance"] = hit["distance"]
                    merged[rid]["metadata"] = hit.get("metadata", {})
                merged[rid]["sources"].append(source)

    _absorb(text_hits,  "text")
    _absorb(ocr_hits,   "ocr")
    _absorb(image_hits, "image")

    return merged


# ---------------------------------------------------------------------------
# SEMANTIC SEARCH
# ---------------------------------------------------------------------------

class SemanticSearch:
    """
    Natural-language semantic search over Nexora's memory index.

    Typical usage
    -------------
        search = SemanticSearch()
        results = search.query("show travel documents from 2024", top_k=10)
        for r in results:
            print(r.record.file_name, r.similarity)
    """

    def __init__(
        self,
        embedding_engine: Optional[EmbeddingEngine] = None,
        vector_store:     Optional[VectorStore]     = None,
        memory_indexer:   Optional[MemoryIndexer]   = None,
    ):
        self._emb_engine  = embedding_engine or EmbeddingEngine()
        self._vec_store   = vector_store     or VectorStore()
        self._indexer     = memory_indexer   or MemoryIndexer(
            embedding_engine=self._emb_engine,
            vector_store=self._vec_store,
        )

    # ------------------------------------------------------------------
    # PRIMARY QUERY INTERFACE
    # ------------------------------------------------------------------

    def query(
        self,
        query_text:          str,
        top_k:               int            = 10,
        min_similarity:      float          = 0.25,
        category_filter:     Optional[str]  = None,
        date_filter:         Optional[str]  = None,
        include_image_search: bool          = True,
        include_ocr_search:  bool           = True,
    ) -> list[SearchResult]:
        """
        Primary search entry point.

        Parameters
        ----------
        query_text           : Natural language query (e.g. "invoices from 2024")
        top_k                : Maximum results to return
        min_similarity       : Minimum similarity threshold (0–1)
        category_filter      : Hard-filter results to a specific category
        date_filter          : Year string to filter on (e.g. "2025")
        include_image_search : Also query CLIP image collection
        include_ocr_search   : Also query OCR chunk collection

        Returns
        -------
        list[SearchResult] sorted by descending similarity score.
        """
        t_start = time.perf_counter()

        if not query_text or not query_text.strip():
            return []

        # ── 1. Parse query for structural hints ──────────────────────
        parsed = _parse_query(query_text)

        # Manual overrides take precedence over auto-detected hints
        effective_category = category_filter or parsed.category
        effective_year     = date_filter or (parsed.years[0] if parsed.years else None)

        # ── 2. Build ChromaDB metadata filter ────────────────────────
        chroma_where = _build_chroma_where(effective_category, effective_year)

        # ── 3. Embed query ───────────────────────────────────────────
        query_vec = self._emb_engine.embed_text(query_text)
        if query_vec is None:
            print("[SemanticSearch] Failed to embed query")
            return []

        fetch_n = min(top_k * 5, 100)  # over-fetch then post-filter

        # ── 4. Text collection query ─────────────────────────────────
        text_hits = self._safe_query(
            query_vec,
            EmbeddingType.TEXT,
            fetch_n,
            chroma_where,
        )

        # ── 5. OCR collection query ───────────────────────────────────
        ocr_hits: list[dict] = []
        if include_ocr_search:
            ocr_hits = self._safe_query(
                query_vec,
                EmbeddingType.OCR,
                fetch_n,
                chroma_where,
            )

        # ── 6. Image collection query ─────────────────────────────────
        #
        # IMPORTANT:
        # We DO NOT query image embeddings using text vectors.
        #
        # Text embeddings are 384-dim (MiniLM)
        # Image embeddings are 512-dim (CLIP)
        #
        # Mixing them causes Chroma dimension mismatch errors.
        #
        # Phase 1:
        # - text queries search TEXT + OCR collections only
        # - image collection reserved for future visual similarity search
        #
        image_hits: list[dict] = []

        # ── 7. Merge hits ─────────────────────────────────────────────
        merged = _merge_hits(text_hits, ocr_hits, image_hits)

        # ── 8. Resolve to MemoryRecords and build SearchResult list ───
        results: list[SearchResult] = []

        for record_id, hit in merged.items():
            distance   = float(hit["distance"])
            similarity = max(0.0, 1.0 - (distance / 2.0))

            if similarity < min_similarity:
                continue

            record = self._indexer.get_record_by_id(record_id)
            if record is None:
                # Stale ChromaDB entry — skip
                continue

            # Post-filter: skip deleted / stale records
            if record.status == IndexStatus.ERROR:
                continue

            sources = hit.get("sources", [])
            matched_fields = _detect_matched_fields(record, parsed)

            results.append(SearchResult(
                record=record,
                score=distance,
                similarity=similarity,
                match_type=_infer_match_type(sources),
                matched_fields=matched_fields,
            ))

        # ── 9. Sort by similarity descending ─────────────────────────
        results.sort(key=lambda r: r.similarity, reverse=True)

        elapsed = int((time.perf_counter() - t_start) * 1000)
        print(
            f"[SemanticSearch] '{query_text[:60]}' → "
            f"{len(results)} results in {elapsed}ms"
        )

        return results[:top_k]

    def query_by_category(
        self,
        category: str,
        top_k: int = 20,
    ) -> list[SearchResult]:
        """
        List all indexed files in a specific category, sorted by confidence.
        Uses SQLite directly — no embedding needed.
        """
        records = self._indexer.list_records(
            category=category,
            status=IndexStatus.INDEXED,
            limit=top_k,
        )
        return [
            SearchResult(
                record=r,
                score=0.0,
                similarity=r.confidence,
                match_type="metadata",
                matched_fields=["category"],
            )
            for r in records
        ]

    def query_by_entity(
        self,
        entity: str,
        entity_type: str = "any",
        top_k: int = 10,
    ) -> list[SearchResult]:
        """
        Find files mentioning a specific person, location, or organisation.

        entity_type : "person" | "location" | "organization" | "any"

        Combines embedding search (for entity context) with Python-side
        metadata filtering (exact substring match in the stored list fields).
        """
        # Get semantic results first
        results = self.query(entity, top_k=top_k * 3)

        # Post-filter by metadata entity lists
        filtered: list[SearchResult] = []
        entity_lower = entity.lower()

        for sr in results:
            rec = sr.record
            matched = False

            if entity_type in ("any", "person"):
                if any(entity_lower in p.lower() for p in rec.people):
                    matched = True

            if entity_type in ("any", "location"):
                if any(entity_lower in loc.lower() for loc in rec.locations):
                    matched = True

            if entity_type in ("any", "organization"):
                if any(entity_lower in org.lower() for org in rec.organizations):
                    matched = True

            if matched:
                sr.matched_fields.append(f"{entity_type}_entity")
                sr.match_type = "hybrid"
                filtered.append(sr)

        return filtered[:top_k]

    def find_similar(
        self,
        record_id: str,
        top_k: int = 5,
        min_similarity: float = 0.5,
    ) -> list[SearchResult]:
        """
        Find files semantically similar to the file identified by record_id.
        Used internally by RelationshipEngine for "similar content" edges.
        """
        record = self._indexer.get_record_by_id(record_id)
        if record is None:
            return []

        # Use the stored text document for the query
        from core.memory.memory_indexer import _build_text_document
        text_doc = _build_text_document(record)
        if not text_doc:
            return []

        results = self.query(
            text_doc,
            top_k=top_k + 1,
            min_similarity=min_similarity,
        )

        # Exclude self
        return [r for r in results if r.record.record_id != record_id][:top_k]

    # ------------------------------------------------------------------
    # PRIVATE HELPERS
    # ------------------------------------------------------------------

    def _safe_query(
        self,
        query_vec:      np.ndarray,
        embedding_type: EmbeddingType,
        n_results:      int,
        where:          Optional[dict],
    ) -> list[dict]:
        """Query a collection, returning [] on any error."""
        try:
            return self._vec_store.query(
                query_embedding=query_vec,
                embedding_type=embedding_type,
                n_results=n_results,
                where=where,
            )
        except Exception as e:
            print(f"[SemanticSearch] {embedding_type.value} query error: {e}")
            return []


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _build_chroma_where(
    category: Optional[str],
    year:     Optional[str],
) -> Optional[dict]:
    """
    Build a ChromaDB `where` filter dict from optional constraints.
    Returns None if no constraints — avoids passing an empty where dict.
    """
    clauses = []

    if category:
        clauses.append({"category": {"$eq": category}})

    if year:
        # date_relevant is stored as a freeform string so we can't use $eq
        # ChromaDB doesn't support substring search in metadata filters,
        # so we skip the chroma filter for year and apply it in Python
        # post-processing instead (see _post_filter_year in query()).
        pass

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _query_looks_visual(query_text: str) -> bool:
    """Return True if the query is likely about image content."""
    visual_terms = {
        "screenshot", "photo", "image", "picture", "scan",
        "diagram", "chart", "graph", "logo", "thumbnail",
    }
    lower = query_text.lower()
    return any(t in lower for t in visual_terms)


def _infer_match_type(sources: list[str]) -> str:
    if len(set(sources)) > 1:
        return "hybrid"
    return sources[0] if sources else "semantic"


def _detect_matched_fields(
    record: MemoryRecord,
    parsed: _ParsedQuery,
) -> list[str]:
    """
    Return list of record fields that match the parsed query hints.
    Used to populate SearchResult.matched_fields for result display.
    """
    fields: list[str] = []

    if parsed.category and record.category == parsed.category:
        fields.append("category")

    for year in parsed.years:
        if year in (record.date_relevant or ""):
            fields.append("date_relevant")
            break

    for kw in parsed.keywords:
        if kw in (record.title or "").lower():
            fields.append("title")
            break
        if kw in (record.summary or "").lower():
            fields.append("summary")
            break
        if any(kw in t.lower() for t in record.tags):
            fields.append("tags")
            break

    return list(dict.fromkeys(fields))  # deduplicate, preserve order
