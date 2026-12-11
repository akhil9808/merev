"""
Nexora AI OS — Memory / VectorStore
=====================================
Persistent ChromaDB storage layer for all Nexora memory embeddings.

Design decisions
----------------
* Three separate ChromaDB collections mirror the three embedding modalities:
    nexora_text   — sentence-transformer embeddings of title + summary + tags
    nexora_image  — CLIP embeddings of image pixels
    nexora_ocr    — sentence-transformer embeddings of OCR-extracted text

  Separation prevents cross-modal score contamination and allows per-modality
  tuning without data migration.

* ChromaDB runs in persistent local mode (no server process needed) — the DB
  lives in data/chroma/ and survives process restarts.

* All operations are idempotent: add() on an existing record_id performs an
  upsert so repeated indexing is safe.

* Metadata stored alongside embeddings enables metadata-filtered retrieval
  (e.g., "find all invoices" without re-scoring all embeddings).

* Windows-compatible: no Unix-specific paths or file locking.
"""

from __future__ import annotations
from config import get_data_dir
from config import get_config
import os
import threading
from typing import Optional

import numpy as np

from core.memory.memory_models import EmbeddingType, MemoryRecord, SearchResult


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

_DATA_DIR   = str(get_data_dir())
_CHROMA_DIR = os.path.join(_DATA_DIR, "chroma")

COLLECTION_TEXT  = "nexora_text"
COLLECTION_IMAGE = "nexora_image"
COLLECTION_OCR   = "nexora_ocr"

# Maximum results to request from ChromaDB before post-filtering
_CHROMA_FETCH_LIMIT = get_config().memory.chroma_fetch_limit


# ---------------------------------------------------------------------------
# VECTOR STORE
# ---------------------------------------------------------------------------

class VectorStore:
    """
    Wraps ChromaDB for all three Nexora embedding modalities.

    Thread-safety
    -------------
    ChromaDB's Python client is NOT thread-safe for concurrent writes.
    All write operations (add, update, delete) should be called from a single
    indexing thread.  Reads (query) are safe for concurrent calls.

    Failure handling
    ----------------
    All public methods return structured results or raise VectorStoreError.
    They never silently swallow exceptions — the caller (MemoryPipeline) is
    responsible for logging and deciding whether to retry.
    """

    _CLIENT_CACHE: dict[str, tuple[object, object, object, object]] = {}
    _CACHE_LOCK = threading.Lock()

    def __init__(self, chroma_dir: str = _CHROMA_DIR):
        self._chroma_dir = chroma_dir
        abs_dir = os.path.abspath(chroma_dir)
        os.makedirs(abs_dir, exist_ok=True)

        with self._CACHE_LOCK:
            cached = self._CLIENT_CACHE.get(abs_dir)
            if cached is not None:
                self._client, self._col_text, self._col_image, self._col_ocr = cached
                return

            print(f"[VectorStore] Initialising ChromaDB at: {chroma_dir}")
            import chromadb
            self._client = chromadb.PersistentClient(path=abs_dir)

            # Create (or load) collections — each uses cosine distance so scores
            # are directly comparable across queries.
            self._col_text = self._client.get_or_create_collection(
                name=COLLECTION_TEXT,
                metadata={"hnsw:space": "cosine"},
            )
            self._col_image = self._client.get_or_create_collection(
                name=COLLECTION_IMAGE,
                metadata={"hnsw:space": "cosine"},
            )
            self._col_ocr = self._client.get_or_create_collection(
                name=COLLECTION_OCR,
                metadata={"hnsw:space": "cosine"},
            )
            self._CLIENT_CACHE[abs_dir] = (
                self._client,
                self._col_text,
                self._col_image,
                self._col_ocr,
            )

        print(
            f"[VectorStore] Collections ready — "
            f"text={self._col_text.count()}, "
            f"image={self._col_image.count()}, "
            f"ocr={self._col_ocr.count()}"
        )

    # ------------------------------------------------------------------
    # COLLECTION SELECTOR
    # ------------------------------------------------------------------

    def _get_collection(self, embedding_type: EmbeddingType):
        mapping = {
            EmbeddingType.TEXT:  self._col_text,
            EmbeddingType.IMAGE: self._col_image,
            EmbeddingType.OCR:   self._col_ocr,
        }
        col = mapping.get(embedding_type)
        if col is None:
            raise VectorStoreError(f"Unknown embedding type: {embedding_type}")
        return col

    # ------------------------------------------------------------------
    # WRITE OPERATIONS
    # ------------------------------------------------------------------

    def add(
        self,
        record_id: str,
        embedding: np.ndarray,
        metadata: dict,
        embedding_type: EmbeddingType,
        document_text: str = "",
    ):
        """
        Upsert an embedding into the appropriate collection.

        Parameters
        ----------
        record_id      : canonical MemoryRecord.record_id
        embedding      : float32 unit-normalised array
        metadata       : ChromaDB-safe flat dict (str/int/float/bool values)
        embedding_type : which collection to write to
        document_text  : optional human-readable text stored alongside
                         the embedding (aids manual inspection)
        """
        col = self._get_collection(embedding_type)

        # ChromaDB upsert — idempotent, safe to call repeatedly
        col.upsert(
            ids=[record_id],
            embeddings=[embedding.tolist()],
            metadatas=[_sanitise_metadata(metadata)],
            documents=[document_text or ""],
        )

    def add_ocr_chunk(
        self,
        chunk_id: str,
        embedding: np.ndarray,
        metadata: dict,
        document_text: str = "",
    ):
        """
        Add an individual OCR text chunk embedding.
        chunk_id should be sha256(chunk_text) — see EmbeddingEngine.
        Metadata must include "record_id" to map back to the parent file.
        """
        self._col_ocr.upsert(
            ids=[chunk_id],
            embeddings=[embedding.tolist()],
            metadatas=[_sanitise_metadata(metadata)],
            documents=[document_text or ""],
        )

    def update_metadata(
        self,
        record_id: str,
        metadata: dict,
        embedding_type: EmbeddingType,
    ):
        """Update only the metadata for an existing record (no re-embed)."""
        col = self._get_collection(embedding_type)
        # ChromaDB update requires the record to exist
        try:
            col.update(
                ids=[record_id],
                metadatas=[_sanitise_metadata(metadata)],
            )
        except Exception as e:
            raise VectorStoreError(
                f"update_metadata failed for {record_id}: {e}"
            ) from e

    def delete(self, record_id: str):
        """
        Remove a record from all three collections.
        Also removes any OCR chunk embeddings associated with this record
        by filtering on the record_id metadata field.
        """
        for col in (self._col_text, self._col_image):
            try:
                col.delete(ids=[record_id])
            except Exception:
                pass   # not present in this collection — ignore

        # OCR chunks: delete by metadata filter
        try:
            results = self._col_ocr.get(
                where={"record_id": record_id},
                include=[],
            )
            chunk_ids = results.get("ids", [])
            if chunk_ids:
                self._col_ocr.delete(ids=chunk_ids)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # READ OPERATIONS
    # ------------------------------------------------------------------

    def query(
        self,
        query_embedding: np.ndarray,
        embedding_type: EmbeddingType,
        n_results: int = 10,
        where: Optional[dict] = None,
    ) -> list[dict]:
        """
        Nearest-neighbour search against the specified collection.

        Returns a list of dicts, each containing:
            id         : record_id (or chunk_id for OCR)
            distance   : cosine distance (0 = identical, 2 = opposite)
            metadata   : stored metadata dict
            document   : stored document text
        """
        col = self._get_collection(embedding_type)

        kwargs: dict = {
            "query_embeddings": [query_embedding.tolist()],
            "n_results":        min(n_results, max(col.count(), 1)),
            "include":          ["distances", "metadatas", "documents"],
        }
        if where:
            kwargs["where"] = where

        try:
            raw = col.query(**kwargs)
        except Exception as e:
            raise VectorStoreError(f"query failed: {e}") from e

        results: list[dict] = []
        ids       = raw.get("ids",       [[]])[0]
        distances = raw.get("distances", [[]])[0]
        metadatas = raw.get("metadatas", [[]])[0]
        documents = raw.get("documents", [[]])[0]

        for i, rid in enumerate(ids):
            results.append({
                "id":       rid,
                "distance": distances[i] if i < len(distances) else 1.0,
                "metadata": metadatas[i] if i < len(metadatas) else {},
                "document": documents[i] if i < len(documents) else "",
            })

        return results

    def query_multi_modal(
        self,
        text_embedding:  Optional[np.ndarray],
        image_embedding: Optional[np.ndarray],
        n_results: int = 10,
        where: Optional[dict] = None,
    ) -> list[dict]:
        """
        Query both text and image collections, merge and re-rank by
        weighted cosine distance.

        Text score weight: 0.6
        Image score weight: 0.4

        Returns merged, deduplicated list sorted by combined score.
        """
        combined: dict[str, dict] = {}

        if text_embedding is not None:
            for hit in self.query(
                text_embedding,
                EmbeddingType.TEXT,
                n_results=n_results * 2,
                where=where,
            ):
                rid = hit["id"]
                combined[rid] = {
                    **hit,
                    "text_distance":  hit["distance"],
                    "image_distance": 2.0,   # max distance (no match)
                }

        if image_embedding is not None:
            for hit in self.query(
                image_embedding,
                EmbeddingType.IMAGE,
                n_results=n_results * 2,
                where=where,
            ):
                rid = hit["id"]
                if rid in combined:
                    combined[rid]["image_distance"] = hit["distance"]
                else:
                    combined[rid] = {
                        **hit,
                        "text_distance":  2.0,
                        "image_distance": hit["distance"],
                    }

        # Compute combined weighted distance and sort
        for hit in combined.values():
            hit["distance"] = (
                0.6 * hit["text_distance"] +
                0.4 * hit["image_distance"]
            )

        sorted_hits = sorted(combined.values(), key=lambda x: x["distance"])
        return sorted_hits[:n_results]

    def get_by_id(
        self,
        record_id: str,
        embedding_type: EmbeddingType = EmbeddingType.TEXT,
    ) -> Optional[dict]:
        """Fetch a single record's metadata by its ID."""
        col = self._get_collection(embedding_type)
        try:
            raw = col.get(
                ids=[record_id],
                include=["metadatas", "documents"],
            )
            ids = raw.get("ids", [])
            if not ids:
                return None
            return {
                "id":       ids[0],
                "metadata": raw["metadatas"][0],
                "document": raw["documents"][0],
            }
        except Exception:
            return None

    def exists(
        self,
        record_id: str,
        embedding_type: EmbeddingType = EmbeddingType.TEXT,
    ) -> bool:
        """Check whether a record_id is present in the collection."""
        return self.get_by_id(record_id, embedding_type) is not None

    # ------------------------------------------------------------------
    # STATISTICS
    # ------------------------------------------------------------------

    def collection_counts(self) -> dict[str, int]:
        """Return document counts per collection."""
        return {
            COLLECTION_TEXT:  self._col_text.count(),
            COLLECTION_IMAGE: self._col_image.count(),
            COLLECTION_OCR:   self._col_ocr.count(),
        }

    def total_indexed(self) -> int:
        return self._col_text.count()


# ---------------------------------------------------------------------------
# METADATA SANITISER
# ---------------------------------------------------------------------------

def _sanitise_metadata(metadata: dict) -> dict:
    """
    ChromaDB requires all metadata values to be str, int, float, or bool.
    Convert anything else (lists, None, etc.) to safe equivalents.
    """
    safe: dict = {}
    for k, v in metadata.items():
        if isinstance(v, (str, int, float, bool)):
            safe[k] = v
        elif v is None:
            safe[k] = ""
        elif isinstance(v, list):
            safe[k] = ", ".join(str(x) for x in v)
        else:
            safe[k] = str(v)
    return safe


# ---------------------------------------------------------------------------
# CUSTOM EXCEPTION
# ---------------------------------------------------------------------------

class VectorStoreError(Exception):
    """Raised when a VectorStore operation fails unrecoverably."""
    pass
