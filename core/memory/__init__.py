"""
Nexora AI OS — Semantic Memory Core
=====================================
Phase 1 implementation of the local-first memory system.

Public surface
--------------
The recommended integration pattern is through MemoryPipeline, which owns
all sub-components and exposes a clean, stable API:

    from core.memory import MemoryPipeline

    pipeline = MemoryPipeline()

    # After FileAnalyzer.analyze():
    result = pipeline.index_from_analysis(analysis_result)

    # After FileClassifier.classify() → AUTO_ORGANIZE:
    result = pipeline.index_classified(analysis_result, classification_decision)

    # Natural language search:
    hits = pipeline.search("find invoices from 2024")
    hits = pipeline.search("show travel documents")
    hits = pipeline.search("find files mentioning Japan")

    # After Organizer moves a file:
    pipeline.mark_file_moved(old_path, new_path)

    # Stats:
    print(pipeline.stats())

Advanced usage
--------------
Import individual components when you need lower-level control:

    from core.memory import (
        EmbeddingEngine,
        VectorStore,
        MemoryIndexer,
        SemanticSearch,
        RelationshipEngine,
        DuplicateDetector,
        MemoryRecord,
        SearchResult,
        IndexStatus,
        EmbeddingType,
    )

Architecture
------------
    MemoryPipeline (orchestrator)
      ├── MemoryIndexer       — SQLite persistence + incremental indexing
      │     └── EmbeddingEngine — sentence-transformers + CLIP
      │     └── VectorStore    — ChromaDB (3 collections)
      ├── SemanticSearch      — NL query + OCR + image search
      ├── RelationshipEngine  — semantic edge graph
      └── DuplicateDetector   — pHash + embedding similarity

All components are local-first, offline-capable, and Windows-compatible.
No cloud API calls are made at any point.
"""

from core.memory.memory_models import (
    EmbeddingType,
    IndexStatus,
    MemoryPipelineResult,
    MemoryRecord,
    Relationship,
    RelationshipType,
    SearchResult,
)

from core.memory.embedding_engine import EmbeddingEngine
from core.memory.vector_store import VectorStore, VectorStoreError
from core.memory.memory_indexer import MemoryIndexer
from core.memory.semantic_search import SemanticSearch
from core.memory.relationship_engine import RelationshipEngine
from core.memory.duplicate_detector import DuplicateDetector, DuplicateMatch, DuplicateReport
from core.memory.memory_pipeline import MemoryPipeline


__all__ = [
    # Pipeline (primary entry point)
    "MemoryPipeline",

    # Models
    "MemoryRecord",
    "SearchResult",
    "Relationship",
    "MemoryPipelineResult",
    "DuplicateMatch",
    "DuplicateReport",

    # Enums
    "EmbeddingType",
    "IndexStatus",
    "RelationshipType",

    # Components (advanced use)
    "EmbeddingEngine",
    "VectorStore",
    "VectorStoreError",
    "MemoryIndexer",
    "SemanticSearch",
    "RelationshipEngine",
    "DuplicateDetector",
]
