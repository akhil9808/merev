"""
Nexora AI OS — Memory / EmbeddingEngine
========================================
Produces sentence-transformer and CLIP embeddings for all file modalities.

Key design decisions
--------------------
* Single lazy-loaded model per modality — avoids repeated CUDA/CPU init.
* Deterministic chunk IDs: sha256(text_chunk) — safe to re-run without duplication.
* Embedding cache keyed on (model_name, input_hash) stored in SQLite — fully
  offline and survives process restarts.
* Batch processing: callers can pass lists for throughput-efficient encoding.
* No cloud calls whatsoever. All models downloaded once to local cache dir.

Models used
-----------
  Text / OCR : all-MiniLM-L6-v2   (384-dim, fast, excellent recall)
  Image      : openai/clip-vit-base-patch32 via sentence-transformers CLIP wrapper
               (512-dim, zero-shot image similarity)

Both models are MIT-licensed and run offline after first download.
"""

from __future__ import annotations
from config import get_config
from config import get_data_dir


import gc
import hashlib
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Optional

import numpy as np

# Lazy imports — deferred so the module can be imported without GPU overhead
# until the first actual embedding call.
_SentenceTransformer = None
_ClipModel           = None
_MODEL_LOCK          = threading.RLock()
_ACTIVE_EMBED_OPS    = 0
_LAST_TEXT_USED_AT   = 0.0
_LAST_UNLOAD_AT      = 0.0
DEFAULT_EMBED_IDLE_SECONDS = float(get_config("memory.embedding_idle_unload_seconds", 300.0))


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

TEXT_MODEL_NAME = get_config("memory.text_embedding_model", "all-MiniLM-L6-v2")
IMAGE_MODEL_NAME = get_config("memory.image_embedding_model", "clip-ViT-B-32")

# Chunking for long texts (OCR output can be thousands of tokens)
CHUNK_SIZE_CHARS = int(get_config("memory.chunk_size_chars", 1000))
CHUNK_OVERLAP_CHARS = int(get_config("memory.chunk_overlap_chars", 100))

# Embedding dimension constants (used by VectorStore to pre-validate)
TEXT_EMBEDDING_DIM  = 384
IMAGE_EMBEDDING_DIM = 512

# Local model cache directory — respects NEXORA_DATA_DIR env var
_DATA_DIR       = str(get_data_dir())
_MODELS_DIR     = os.path.join(_DATA_DIR, "models")
_EMB_CACHE_PATH = os.path.join(_DATA_DIR, "embedding_cache.db")


# ---------------------------------------------------------------------------
# INTERNAL HELPERS
# ---------------------------------------------------------------------------

def _content_hash(text: str) -> str:
    """Deterministic hash of text content (for cache keys and chunk IDs)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _chunk_text(text: str) -> list[str]:
    """
    Split long text into overlapping chunks for embedding.

    Strategy: split on sentence boundaries where possible, fall back to
    character count.  Overlap preserves context across chunk edges.
    """
    if len(text) <= CHUNK_SIZE_CHARS:
        return [text]

    chunks: list[str] = []
    start = 0

    while start < len(text):
        end = start + CHUNK_SIZE_CHARS

        # Try to break at a sentence boundary within the last 200 chars
        if end < len(text):
            boundary = text.rfind(". ", start + CHUNK_SIZE_CHARS - 200, end)
            if boundary != -1:
                end = boundary + 1  # include the period

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        start = end - CHUNK_OVERLAP_CHARS

    return chunks


def _get_text_model():
    """Thread-safe lazy-load of the single shared sentence-transformers text model."""
    global _SentenceTransformer, _LAST_TEXT_USED_AT
    with _MODEL_LOCK:
        if _SentenceTransformer is None:
            from core.runtime.resource_lifecycle import get_lifecycle_registry

            with get_lifecycle_registry().admitted_operation(
                operation="embedding_text_load",
                estimated_ram_mb=420.0,
            ) as lease:
                if not lease.admitted:
                    print(f"[EmbeddingEngine] Text model load deferred: {lease.reason}")
                    return None
                from sentence_transformers import SentenceTransformer
                os.makedirs(_MODELS_DIR, exist_ok=True)
                print(f"[EmbeddingEngine] Loading text model: {TEXT_MODEL_NAME}")
                _SentenceTransformer = SentenceTransformer(
                    TEXT_MODEL_NAME,
                    cache_folder=_MODELS_DIR,
                )
                print("[EmbeddingEngine] Text model ready")
        _LAST_TEXT_USED_AT = time.monotonic()
        return _SentenceTransformer


def _get_clip_model():
    """Thread-safe lazy-load of CLIP image model."""
    global _ClipModel
    with _MODEL_LOCK:
        if _ClipModel is None:
            from core.runtime.resource_lifecycle import get_lifecycle_registry

            with get_lifecycle_registry().admitted_operation(
                operation="embedding_clip_load",
                estimated_ram_mb=600.0,
            ) as lease:
                if not lease.admitted:
                    print(f"[EmbeddingEngine] CLIP model load deferred: {lease.reason}")
                    return None
                from sentence_transformers import SentenceTransformer
                os.makedirs(_MODELS_DIR, exist_ok=True)
                print(f"[EmbeddingEngine] Loading CLIP model: {IMAGE_MODEL_NAME}")
                _ClipModel = SentenceTransformer(
                    IMAGE_MODEL_NAME,
                    cache_folder=_MODELS_DIR,
                )
                print("[EmbeddingEngine] CLIP model ready")
        return _ClipModel


@contextmanager
def _active_embedding_guard():
    """Track active embedding operations so idle-unload never interrupts in-flight work."""
    global _ACTIVE_EMBED_OPS, _LAST_TEXT_USED_AT
    with _MODEL_LOCK:
        _ACTIVE_EMBED_OPS += 1
        _LAST_TEXT_USED_AT = time.monotonic()
    try:
        yield
    finally:
        with _MODEL_LOCK:
            _ACTIVE_EMBED_OPS = max(0, _ACTIVE_EMBED_OPS - 1)
            _LAST_TEXT_USED_AT = time.monotonic()


def is_text_model_loaded() -> bool:
    """Return True if the shared text embedding model is currently resident."""
    with _MODEL_LOCK:
        return _SentenceTransformer is not None


def get_embedding_lifecycle_status() -> dict:
    """Return thread-safe lifecycle telemetry for the shared text model."""
    with _MODEL_LOCK:
        return {
            "loaded": _SentenceTransformer is not None,
            "active_ops": _ACTIVE_EMBED_OPS,
            "last_used_at": _LAST_TEXT_USED_AT,
            "last_unload_at": _LAST_UNLOAD_AT,
            "model_name": TEXT_MODEL_NAME,
        }


def unload_text_model(force: bool = False) -> bool:
    """
    Safely release the shared text embedding model when idle.
    Refuses to unload while any consumer is actively encoding unless force=True.
    """
    global _SentenceTransformer, _LAST_UNLOAD_AT
    with _MODEL_LOCK:
        if _SentenceTransformer is None:
            return False
        if _ACTIVE_EMBED_OPS > 0 and not force:
            return False
        _SentenceTransformer = None
        _LAST_UNLOAD_AT = time.monotonic()
    gc.collect()
    return True


def unload_text_model_if_idle(
    idle_seconds: Optional[float] = None,
    min_reload_cooldown_seconds: float = 30.0,
) -> bool:
    """Unload the shared text model only if idle beyond `idle_seconds` and not thrashing."""
    threshold = DEFAULT_EMBED_IDLE_SECONDS if idle_seconds is None else float(idle_seconds)
    now = time.monotonic()
    with _MODEL_LOCK:
        if _SentenceTransformer is None or _ACTIVE_EMBED_OPS > 0:
            return False
        if (now - _LAST_TEXT_USED_AT) < threshold:
            return False
        if _LAST_UNLOAD_AT > 0 and (now - _LAST_UNLOAD_AT) < min_reload_cooldown_seconds:
            return False
    return unload_text_model(force=False)


def encode_shared_text(text: str) -> Optional[list[float]]:
    """
    Encode a single text string using the shared text model instance.
    Shared entry point for VectorStore and other memory consumers.
    """
    if not text or not str(text).strip():
        return None
    try:
        with _active_embedding_guard():
            model = _get_text_model()
            vec = model.encode(
                [str(text).strip()],
                normalize_embeddings=True,
                show_progress_bar=False,
            )[0]
            return vec.tolist() if hasattr(vec, "tolist") else list(vec)
    except Exception as exc:
        print(f"[EmbeddingEngine] encode_shared_text error: {exc}")
        return None


# ---------------------------------------------------------------------------
# EMBEDDING CACHE  (SQLite, local-first)
# ---------------------------------------------------------------------------

class _EmbeddingCache:
    """
    Persistent key → embedding cache backed by SQLite.

    Key schema: "<model_name>|<content_hash>"
    Value: numpy float32 array stored as raw bytes BLOB.

    This means identical text embedded with the same model is never
    re-computed even across separate Nexora process restarts.
    """

    def __init__(self, db_path: str = _EMB_CACHE_PATH):
        self._db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_schema()

    def _init_schema(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS embedding_cache (
                cache_key   TEXT PRIMARY KEY,
                embedding   BLOB NOT NULL,
                dim         INTEGER NOT NULL,
                created_at  REAL NOT NULL
            )
        """)
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ec_key ON embedding_cache(cache_key)"
        )
        self._conn.commit()

    def _make_key(self, model_name: str, content_hash: str) -> str:
        return f"{model_name}|{content_hash}"

    def get(
        self,
        model_name: str,
        content_hash: str,
    ) -> Optional[np.ndarray]:
        key = self._make_key(model_name, content_hash)
        row = self._conn.execute(
            "SELECT embedding, dim FROM embedding_cache WHERE cache_key = ?",
            (key,)
        ).fetchone()
        if row is None:
            return None
        blob, dim = row
        return np.frombuffer(blob, dtype=np.float32).reshape(dim)

    def set(
        self,
        model_name: str,
        content_hash: str,
        embedding: np.ndarray,
    ):
        key  = self._make_key(model_name, content_hash)
        blob = embedding.astype(np.float32).tobytes()
        dim  = embedding.shape[0]
        self._conn.execute(
            """
            INSERT OR REPLACE INTO embedding_cache
                (cache_key, embedding, dim, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (key, blob, dim, time.time())
        )
        self._conn.commit()

    def purge_old(self, max_age_days: int = 90):
        """Remove cache entries older than max_age_days."""
        cutoff = time.time() - max_age_days * 86400
        deleted = self._conn.execute(
            "DELETE FROM embedding_cache WHERE created_at < ?",
            (cutoff,)
        ).rowcount
        self._conn.commit()
        if deleted:
            print(f"[EmbeddingCache] Purged {deleted} old entries")

    def close(self):
        self._conn.close()


# ---------------------------------------------------------------------------
# MAIN ENGINE
# ---------------------------------------------------------------------------

class EmbeddingEngine:
    """
    Unified embedding engine for all Nexora memory modalities.

    Usage
    -----
        engine = EmbeddingEngine()

        # Text / OCR
        vec = engine.embed_text("Invoice from HDFC Bank October 2025")
        vecs = engine.embed_text_chunks("...long OCR output...")  # auto-chunks

        # Image
        vec = engine.embed_image("/path/to/passport_scan.jpg")

        # Batch
        vecs = engine.embed_texts_batch(["doc 1", "doc 2", "doc 3"])

    All methods return numpy float32 arrays normalised to unit length.
    Returns None on failure (never raises in production; caller must check).
    """

    def __init__(self):
        self._cache = _EmbeddingCache()

    # ------------------------------------------------------------------
    # TEXT / OCR EMBEDDING
    # ------------------------------------------------------------------

    def embed_text(self, text: str) -> Optional[np.ndarray]:
        """
        Embed a single text string.
        Returns a (384,) float32 unit-normalised array, or None on error.
        """
        if not text or not text.strip():
            return None

        text = text.strip()
        content_hash = _content_hash(text)

        cached = self._cache.get(TEXT_MODEL_NAME, content_hash)
        if cached is not None:
            return cached

        try:
            with _active_embedding_guard():
                model = _get_text_model()
                embedding = model.encode(
                    [text],
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )[0].astype(np.float32)

            self._cache.set(TEXT_MODEL_NAME, content_hash, embedding)
            return embedding

        except Exception as e:
            print(f"[EmbeddingEngine] embed_text error: {e}")
            return None

    def embed_text_chunks(self, text: str) -> list[tuple[str, np.ndarray]]:
        """
        Split long text into chunks and embed each.
        Returns list of (chunk_id, embedding) tuples.
        chunk_id = sha256(chunk_text) — deterministic and collision-free.

        Used for long OCR output or document bodies that exceed the model's
        512-token context window.
        """
        chunks = _chunk_text(text)
        results: list[tuple[str, np.ndarray]] = []

        for chunk in chunks:
            if not chunk.strip():
                continue
            chunk_id = _content_hash(chunk)
            vec = self.embed_text(chunk)
            if vec is not None:
                results.append((chunk_id, vec))

        return results

    def embed_texts_batch(self, texts: list[str]) -> list[Optional[np.ndarray]]:
        """
        Batch-encode a list of texts efficiently.
        Texts already in cache are served from cache; remainder encoded in one
        model.encode() call to maximise GPU/CPU utilisation.
        """
        if not texts:
            return []

        results: list[Optional[np.ndarray]] = [None] * len(texts)
        uncached_indices: list[int] = []
        uncached_texts:   list[str] = []

        # Pass 1: serve from cache
        for i, text in enumerate(texts):
            if not text or not text.strip():
                continue
            h = _content_hash(text.strip())
            cached = self._cache.get(TEXT_MODEL_NAME, h)
            if cached is not None:
                results[i] = cached
            else:
                uncached_indices.append(i)
                uncached_texts.append(text.strip())

        # Pass 2: batch-encode uncached
        if uncached_texts:
            try:
                with _active_embedding_guard():
                    model = _get_text_model()
                    embeddings = model.encode(
                        uncached_texts,
                        normalize_embeddings=True,
                        show_progress_bar=False,
                        batch_size=32,
                    ).astype(np.float32)

                for idx, (orig_i, text) in enumerate(
                    zip(uncached_indices, uncached_texts)
                ):
                    vec = embeddings[idx]
                    self._cache.set(TEXT_MODEL_NAME, _content_hash(text), vec)
                    results[orig_i] = vec

            except Exception as e:
                print(f"[EmbeddingEngine] embed_texts_batch error: {e}")

        return results

    # ------------------------------------------------------------------
    # IMAGE EMBEDDING  (CLIP)
    # ------------------------------------------------------------------

    def embed_image(self, image_path: str) -> Optional[np.ndarray]:
        """
        Produce a CLIP image embedding for the given image file.
        Returns a (512,) float32 unit-normalised array, or None on error.

        Cache key is derived from the file's sha256 bytes hash — not the path —
        so renamed or moved files don't re-embed.
        """
        if not os.path.exists(image_path):
            print(f"[EmbeddingEngine] embed_image: file not found: {image_path}")
            return None

        # Use file content hash for cache key (path-independent)
        try:
            file_hash = _file_bytes_hash(image_path)
        except Exception as e:
            print(f"[EmbeddingEngine] embed_image hash error: {e}")
            return None

        cached = self._cache.get(IMAGE_MODEL_NAME, file_hash)
        if cached is not None:
            return cached

        try:
            from PIL import Image as PILImage

            model = _get_clip_model()
            img   = PILImage.open(image_path).convert("RGB")

            embedding = model.encode(
                [img],
                normalize_embeddings=True,
                show_progress_bar=False,
            )[0].astype(np.float32)

            self._cache.set(IMAGE_MODEL_NAME, file_hash, embedding)
            return embedding

        except Exception as e:
            print(f"[EmbeddingEngine] embed_image error for {image_path}: {e}")
            return None

    def embed_images_batch(
        self,
        image_paths: list[str],
    ) -> list[Optional[np.ndarray]]:
        """
        Batch-embed a list of image files using CLIP.
        Respects per-file cache — only new/changed images are re-encoded.
        """
        if not image_paths:
            return []

        results: list[Optional[np.ndarray]] = [None] * len(image_paths)
        uncached_indices: list[int] = []
        uncached_hashes:  list[str] = []
        uncached_paths:   list[str] = []

        for i, path in enumerate(image_paths):
            if not os.path.exists(path):
                continue
            try:
                fh = _file_bytes_hash(path)
            except Exception:
                continue
            cached = self._cache.get(IMAGE_MODEL_NAME, fh)
            if cached is not None:
                results[i] = cached
            else:
                uncached_indices.append(i)
                uncached_hashes.append(fh)
                uncached_paths.append(path)

        if uncached_paths:
            try:
                from PIL import Image as PILImage
                model  = _get_clip_model()
                images = [PILImage.open(p).convert("RGB") for p in uncached_paths]
                embeddings = model.encode(
                    images,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                    batch_size=16,
                ).astype(np.float32)

                for idx, (orig_i, fh) in enumerate(
                    zip(uncached_indices, uncached_hashes)
                ):
                    vec = embeddings[idx]
                    self._cache.set(IMAGE_MODEL_NAME, fh, vec)
                    results[orig_i] = vec

            except Exception as e:
                print(f"[EmbeddingEngine] embed_images_batch error: {e}")

        return results

    # ------------------------------------------------------------------
    # UTILITY
    # ------------------------------------------------------------------

    def aggregate_chunk_embeddings(
        self,
        chunk_vecs: list[tuple[str, np.ndarray]],
        strategy: str = "mean",
    ) -> Optional[np.ndarray]:
        """
        Combine multiple chunk embeddings into a single document embedding.

        strategy="mean"  — mean-pool then re-normalise (recommended for retrieval)
        strategy="max"   — max-pool (preserves rare token signal)
        """
        if not chunk_vecs:
            return None

        vecs = np.stack([v for _, v in chunk_vecs], axis=0)

        if strategy == "max":
            agg = vecs.max(axis=0)
        else:
            agg = vecs.mean(axis=0)

        norm = np.linalg.norm(agg)
        if norm > 1e-8:
            agg = agg / norm

        return agg.astype(np.float32)

    def similarity(self, vec_a: np.ndarray, vec_b: np.ndarray) -> float:
        """
        Cosine similarity between two unit-normalised vectors.
        Both vectors must already be L2-normalised (as returned by this engine).
        Returns float in [-1, 1]; higher = more similar.
        """
        return float(np.dot(vec_a, vec_b))

    def close(self):
        """Release the embedding cache connection."""
        self._cache.close()


# ---------------------------------------------------------------------------
# FILE BYTES HASH  (module-private helper)
# ---------------------------------------------------------------------------

def _file_bytes_hash(path: str, chunk_size: int = 65536) -> str:
    """Fast sha256 of file bytes — used as CLIP cache key."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk_size)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _register_embedding_lifecycle() -> None:
    try:
        from core.runtime.resource_lifecycle import (
            ComponentLifecycleHook,
            get_lifecycle_registry,
        )

        get_lifecycle_registry().register(
            ComponentLifecycleHook(
                name="embedding_engine",
                estimated_ram_mb=420.0,
                is_loaded_fn=is_text_model_loaded,
                active_ops_fn=lambda: _ACTIVE_EMBED_OPS,
                unload_fn=unload_text_model,
                shutdown_fn=lambda: unload_text_model(force=True),
                status_fn=get_embedding_lifecycle_status,
            )
        )
    except Exception:
        pass


_register_embedding_lifecycle()
