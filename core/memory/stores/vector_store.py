"""
Canonical Vector Store

Internal semantic vector persistence component used by MemoryHub.

Responsibilities
----------------
- Lazily initialize vector dependencies.
- Persist text embeddings.
- Prevent exact vector-document duplicates.
- Retrieve semantically relevant documents.

Heavy optional dependencies remain lazily imported so that
importing MemoryHub does not initialize ChromaDB or load the
sentence-transformer model.

This module is internal to the memory subsystem.
External callers should use MemoryHub instead.
"""

import hashlib
import os


class VectorStore:
    """
    Internal semantic vector store owned by MemoryHub.

    ChromaDB and SentenceTransformer are initialized only
    when vector storage or retrieval is first requested.
    """

    def __init__(self, base_path: str):
        self._base_path = base_path
        self._available = False
        self._embedder = None
        self._collection = None
        self._uuid = None

    def _init_collection(self):
        """
        Initialize only the ChromaDB collection.

        This intentionally does NOT load the embedding model.
        """

        if self._collection is not None:
            return

        import chromadb

        client = chromadb.PersistentClient(
            path=os.path.join(
                self._base_path,
                "vector_db",
            )
        )

        self._collection = client.get_or_create_collection(
            "nexora"
        )

    def _lazy_init(self):
        if self._available:
            return

        try:
            import chromadb
            import uuid

            self._uuid = uuid

            client = chromadb.PersistentClient(
                path=os.path.join(
                    self._base_path,
                    "vector_db",
                )
            )

            self._collection = (
                client.get_or_create_collection(
                    "nexora"
                )
            )

            self._init_collection()

            # Reuse the single shared MiniLM embedding engine instead of loading a duplicate model
            from core.memory.embedding_engine import encode_shared_text

            self._encode_fn = encode_shared_text
            self._available = True

        except Exception as exc:
            print(
                f"[MemoryHub] Vector store unavailable: {exc}"
            )

    def _encode_text(self, text: str):
        if self._embedder is not None:
            vec = self._embedder.encode(text)
            return vec.tolist() if hasattr(vec, "tolist") else list(vec)
        return self._encode_fn(text)

    def store(
        self,
        text: str,
        metadata=None,
    ):
        self._lazy_init()

        if not self._available:
            return

        if not text:
            return

        if len(text) < 50:
            return

        try:
            embedding = self._encode_text(text)
            if embedding is None:
                return

            existing_hash = hashlib.md5(
                text.encode()
            ).hexdigest()

            existing = self._collection.get(
                ids=[existing_hash]
            )

            if existing.get("ids"):
                print(
                    "[MemoryHub] Vector duplicate skipped"
                )
                return

            self._collection.add(
                ids=[existing_hash],
                embeddings=[embedding],
                documents=[text],
                metadatas=[metadata or {}],
            )

        except Exception as exc:
            print(
                f"[MemoryHub] Vector store error: {exc}"
            )

    def retrieve(
        self,
        query: str,
        n=2,
    ):
        self._lazy_init()

        if not self._available:
            return ""

        try:
            if self._collection.count() == 0:
                return ""

            embedding = self._encode_text(query)
            if embedding is None:
                return ""

            results = self._collection.query(
                query_embeddings=[embedding],
                n_results=n,
            )

            documents = results.get(
                "documents",
                [[]],
            )[0]

            return "\n".join(documents)

        except Exception:
            return ""

    def count(self) -> int:
        """
        Return the number of indexed documents.

        Does NOT load the embedding model.
        """

        try:
            self._init_collection()
            return self._collection.count()

        except Exception:
            return 0