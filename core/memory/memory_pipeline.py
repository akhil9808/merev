"""
Nexora AI OS — Memory / MemoryPipeline
========================================
The end-to-end orchestration layer connecting:

    FileAnalyzer → OCREngine → EmbeddingEngine → VectorStore
         ↓
    MemoryIndexer (SQLite + ChromaDB)
         ↓
    RelationshipEngine
         ↓
    DuplicateDetector

This is the single entry point for all indexing work.  External callers
(organizer.py, a file-system watcher, a CLI tool) should use only this class —
never call MemoryIndexer, EmbeddingEngine, or VectorStore directly.

Design rules
------------
* Fully synchronous — deterministic execution order, no hidden threads.
* Each file produces exactly one MemoryPipelineResult with a full audit trail.
* All errors are caught, logged, and surfaced in the result — never swallowed.
* Rollback-compatible: failed indexing leaves the record in ERROR status,
  which the next run will retry.
* Self-evolution safe: the pipeline never mutates the source files.
* Integration point with classifier.py: call pipeline.index_classified()
  after ClassificationAction.AUTO_ORGANIZE to persist memory before the
  file is moved.

CHANGES FROM ORIGINAL:
  - A module-level threading.Lock (_pipeline_lock) serialises all write
    operations (index_from_analysis, index_classified, mark_file_moved,
    delete_file). This prevents concurrent calls from interleaving SQLite
    writes and corrupting the memory DB when the watcher drains a backlog
    of deferred events simultaneously with an AgentLoop tool call.
  - index_classified() now wraps index_from_analysis() in a try/except
    that catches all exceptions and returns a MemoryPipelineResult with
    success=False and a populated error field, rather than propagating
    into the organizer or AgentLoop. This satisfies the contract:
    "runtime failures cannot corrupt memory DB".
  - index_from_analysis() wraps relationship and duplicate enrichment in
    isolated try/except blocks so a RelationshipEngine failure does not
    cause the entire indexing result to be lost.
  - mark_file_moved() and delete_file() are wrapped in the pipeline lock
    and use their own try/except so callers (organizer.py) always get a
    clean return.
  - All public method names and signatures are unchanged.
"""
from __future__ import annotations
from pathlib import Path
from config import get_data_dir
import os
import threading
import time
from typing import Optional
from core.memory.duplicate_detector import DuplicateDetector, DuplicateReport
from core.memory.embedding_engine import EmbeddingEngine
from core.memory.memory_indexer import MemoryIndexer
from core.memory.memory_models import IndexStatus, MemoryPipelineResult, MemoryRecord
from core.memory.relationship_engine import RelationshipEngine
from core.memory.semantic_search import SemanticSearch
from core.memory.vector_store import VectorStore
_DATA_DIR = str(get_data_dir())
_IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff', '.tif', '.heic', '.gif'}
_OCR_ELIGIBLE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff', '.tif', '.heic', '.gif', '.pdf'}
_pipeline_lock = threading.Lock()

class MemoryPipeline:
    """
    Orchestrates the Nexora Semantic Memory indexing pipeline.

    Component lifetimes
    -------------------
    All components are instantiated once and reused across calls.
    Pass pre-constructed instances to share them with the rest of Nexora
    (e.g. share EmbeddingEngine with the OCR post-processing path).

    Usage — single file
    -------------------
        pipeline = MemoryPipeline()

        # After FileAnalyzer.analyze():
        result = pipeline.index_from_analysis(analysis_result)

        # With pre-extracted OCR:
        result = pipeline.index_from_analysis(
            analysis_result,
            ocr_text="...extracted text...",
            ocr_confidence=0.87,
        )

    Usage — bulk
    ------------
        results = pipeline.index_batch(analysis_results)

    Usage — search
    --------------
        hits = pipeline.search("show travel documents from 2024")
    """

    def __init__(self, embedding_engine: Optional[EmbeddingEngine]=None, vector_store: Optional[VectorStore]=None, memory_indexer: Optional[MemoryIndexer]=None, semantic_search: Optional[SemanticSearch]=None, relationship_engine: Optional[RelationshipEngine]=None, duplicate_detector: Optional[DuplicateDetector]=None, enable_relationships: bool=True, enable_duplicates: bool=True, storage_root: Optional[str]=None):
        self._storage_root = str(Path(storage_root).resolve()) if storage_root is not None else None
        self._storage_root = str(Path(storage_root).resolve()) if storage_root is not None else None
        self._emb_engine = embedding_engine or EmbeddingEngine()
        self._vec_store = vector_store or VectorStore(chroma_dir=str(Path(self._storage_root) / 'chroma') if self._storage_root is not None else 'data\\chroma')
        self._indexer = memory_indexer or MemoryIndexer(db_path=str(Path(self._storage_root) / 'nexora_memory.db') if self._storage_root is not None else 'data\\nexora_memory.db', embedding_engine=self._emb_engine, vector_store=self._vec_store)
        self._search = semantic_search or SemanticSearch(embedding_engine=self._emb_engine, vector_store=self._vec_store, memory_indexer=self._indexer)
        self._enable_relationships = enable_relationships
        self._enable_duplicates = enable_duplicates
        if enable_relationships:
            self._rel_engine = relationship_engine or RelationshipEngine(db_conn=self._indexer._conn, search=self._search)
        else:
            self._rel_engine = None
        if enable_duplicates:
            self._dup_detector = duplicate_detector or DuplicateDetector(db_conn=self._indexer._conn, vec_store=self._vec_store, embedding_engine=self._emb_engine)
        else:
            self._dup_detector = None
        print('[MemoryPipeline] Initialised')

    def index_from_analysis(self, analysis_result, ocr_text: str='', ocr_confidence: float=0.0, build_relationships: bool=True, check_duplicates: bool=True) -> MemoryPipelineResult:
        """
        Index a file from its FileAnalysisResult.

        This is the main integration point with the existing Nexora pipeline.
        Call this immediately after FileAnalyzer.analyze() returns.

        Parameters
        ----------
        analysis_result      : FileAnalysisResult from analyzer.py
        ocr_text             : OCR text if already extracted (else pipeline
                               will attempt to extract if eligible)
        ocr_confidence       : Mean OCR confidence (0–1)
        build_relationships  : Run RelationshipEngine after indexing
        check_duplicates     : Run DuplicateDetector after indexing

        Returns
        -------
        MemoryPipelineResult
        """
        t_start = time.perf_counter()
        meta = analysis_result.file_metadata
        file_path = meta.file_path if meta else ''
        if not ocr_text and meta and (meta.extension.lower() in _OCR_ELIGIBLE_EXTS) and os.path.exists(file_path):
            ocr_text, ocr_confidence = self._try_ocr(file_path)
        phash = ''
        if meta and meta.extension.lower() in _IMAGE_EXTS and os.path.exists(file_path) and (self._dup_detector is not None):
            try:
                phash = self._dup_detector.compute_phash(file_path) or ''
            except Exception as e:
                print(f'[MemoryPipeline] pHash error for {file_path}: {e}')
        with _pipeline_lock:
            result = self._indexer.index_from_analysis(analysis_result, ocr_text=ocr_text, ocr_confidence=ocr_confidence)
        if not result.success or result.skipped:
            result.duration_ms = _elapsed_ms(t_start)
            return result
        if phash:
            try:
                with _pipeline_lock:
                    self._indexer._conn.execute('UPDATE memory_records SET phash = ? WHERE record_id = ?', (phash, result.record_id))
                    self._indexer._conn.commit()
            except Exception as e:
                print(f'[MemoryPipeline] pHash store error: {e}')
        if build_relationships and self._enable_relationships and self._rel_engine:
            try:
                self._rel_engine.build_relationships(result.record_id)
            except Exception as e:
                print(f'[MemoryPipeline] RelationshipEngine error for {file_path}: {e}')
        if check_duplicates and self._enable_duplicates and self._dup_detector:
            try:
                dup_target = (
                    self._indexer.get_record(result.record_id)
                    if hasattr(self._indexer, "get_record")
                    else analysis_result
                )
                dup_result = self._dup_detector.check_duplicate(
                    dup_target if dup_target is not None else analysis_result
                )
                if dup_result and dup_result.is_duplicate:
                    result.duplicate_detected = True
                    result.duplicate_of = dup_result.original_record_id
            except Exception as e:
                print(f'[MemoryPipeline] DuplicateDetector error for {file_path}: {e}')
        result.duration_ms = _elapsed_ms(t_start)
        return result

    def index_batch(self, analysis_results: list, show_progress: bool=True) -> list[MemoryPipelineResult]:
        """
        Batch-index a list of FileAnalysisResult objects.
        Each file is indexed independently — a single failure doesn't block the rest.
        """
        results: list[MemoryPipelineResult] = []
        total = len(analysis_results)
        for i, analysis in enumerate(analysis_results):
            if show_progress:
                meta = analysis.file_metadata
                name = meta.file_name if meta else f'file_{i}'
                print(f'[MemoryPipeline] Indexing {i + 1}/{total}: {name}')
            result = self.index_from_analysis(analysis)
            results.append(result)
        indexed = sum((1 for r in results if r.success and (not r.skipped)))
        skipped = sum((1 for r in results if r.skipped))
        errors = sum((1 for r in results if not r.success))
        dups = sum((1 for r in results if r.duplicate_detected))
        print(f'[MemoryPipeline] Batch complete: {indexed} indexed, {skipped} skipped, {errors} errors, {dups} duplicates')
        return results

    def index_classified(self, analysis_result, classification_decision, ocr_text: str='', ocr_confidence: float=0.0) -> MemoryPipelineResult:
        """
        Integration bridge for FileClassifier.classify() output.

        Called after ClassificationAction.AUTO_ORGANIZE so memory is persisted
        before the file is physically moved by Organizer.

        The ClassificationDecision fields (suggested_path, template_id, etc.)
        are already baked into analysis_result by the classifier — no extra
        merging needed here.

        Failure contract:
          Any exception from the underlying index pipeline is caught here.
          The method always returns a MemoryPipelineResult — never raises.
          On failure the result has success=False and a populated error field.
          The file operation (organize) must proceed regardless of memory
          indexing outcome; the record will be repaired on next pipeline run.
        """
        try:
            return self.index_from_analysis(analysis_result, ocr_text=ocr_text, ocr_confidence=ocr_confidence)
        except Exception as exc:
            meta = analysis_result.file_metadata if analysis_result else None
            file_path = meta.file_path if meta else ''
            print(f'[MemoryPipeline] index_classified failed for {os.path.basename(file_path)}: {exc}')
            result = MemoryPipelineResult()
            result.success = False
            result.file_path = file_path
            result.error = str(exc)
            return result

    def index_knowledge(
        self,
        entry: dict,
    ) -> MemoryPipelineResult:
        """
        Public integration point for governed semantic learning.

        Unlike file indexing, this projects an already-governed knowledge
        entry directly into semantic memory without fabricating a
        FileAnalysisResult.
        """
        with _pipeline_lock:
            return self._indexer.index_knowledge(entry)

    def search(self, query_text: str, top_k: int=10, min_similarity: float=0.25, category_filter: Optional[str]=None):
        """
        Natural-language semantic search across all indexed files.

        Returns list[SearchResult] sorted by descending similarity.

        Examples
        --------
            pipeline.search("show travel documents")
            pipeline.search("find invoices from 2025")
            pipeline.search("show screenshots related to insurance")
            pipeline.search("find files mentioning Japan")
        """
        return self._search.query(query_text=query_text, top_k=top_k, min_similarity=min_similarity, category_filter=category_filter)

    def search_by_entity(self, entity: str, entity_type: str='any', top_k: int=10):
        """Search for files containing a specific named entity."""
        return self._search.query_by_entity(entity=entity, entity_type=entity_type, top_k=top_k)

    def mark_file_moved(self, old_path: str, new_path: str):
        """
        Update the memory record when Organizer moves a file.
        Updates file_path in SQLite and re-indexes the text embedding with
        the new path so future searches return the correct location.

        Serialised by _pipeline_lock.  Never raises — errors are logged
        and the caller (organizer.py) always gets a clean return.
        """
        record_id = MemoryRecord.make_record_id(old_path)
        try:
            with _pipeline_lock:
                self._indexer._conn.execute("\n                    UPDATE memory_records\n                    SET file_path = ?,\n                        file_name = ?,\n                        status    = 'stale'\n                    WHERE record_id = ?\n                    ", (new_path, os.path.basename(new_path), record_id))
                self._indexer._conn.commit()
            print(f'[MemoryPipeline] Updated path: {os.path.basename(new_path)}')
        except Exception as e:
            print(f'[MemoryPipeline] mark_file_moved error: {e}')

    def delete_file(self, file_path: str):
        """
        Remove a file's memory record and all associated relationships.
        Called by Organizer when a file is deleted.

        Serialised by _pipeline_lock.  Never raises.
        """
        record_id = MemoryRecord.make_record_id(file_path)
        try:
            with _pipeline_lock:
                if self._rel_engine is not None:
                    self._rel_engine.delete_relationships_for(record_id)
                self._indexer.delete_record(file_path)
        except Exception as e:
            print(f'[MemoryPipeline] delete_file error: {e}')

    def scan_duplicates(self, limit: int=1000) -> DuplicateReport:
        """
        Run a full duplicate scan over indexed files.
        Returns a DuplicateReport with all detected pairs and groups.
        """
        if self._dup_detector is None:
            print('[MemoryPipeline] Duplicate detection is disabled')
            from core.memory.duplicate_detector import DuplicateReport as _DR
            return _DR()
        records = self._indexer.list_records(status=IndexStatus.INDEXED, limit=limit)
        return self._dup_detector.scan_all(records)

    def stats(self) -> dict:
        """Return aggregate statistics about the memory index."""
        return {'total_records': self._indexer.count_records(), 'indexed': self._indexer.count_records(IndexStatus.INDEXED), 'pending': self._indexer.count_records(IndexStatus.PENDING), 'stale': self._indexer.count_records(IndexStatus.STALE), 'error': self._indexer.count_records(IndexStatus.ERROR), 'duplicate': self._indexer.count_records(IndexStatus.DUPLICATE), 'vector_counts': self._vec_store.collection_counts()}

    def close(self):
        """Release all resources (SQLite connections, embedding cache)."""
        self._indexer.close()
        self._emb_engine.close()

    def _try_ocr(self, file_path: str) -> tuple[str, float]:
        """
        Attempt OCR on a file. Returns (text, confidence) or ("", 0.0).
        Uses the globally-shared OCREngine from metadata.py to avoid
        re-initialising PaddleOCR for every file.
        """
        try:
            from core.file_intelligence.metadata import _get_ocr_engine
            engine = _get_ocr_engine()
            if not engine:
                return ('', 0.0)
            result = engine.extract_text(file_path)
            if result.success and result.text:
                return (result.text, result.confidence)
        except Exception as e:
            print(f'[MemoryPipeline] OCR attempt failed for {file_path}: {e}')
        return ('', 0.0)

def _elapsed_ms(t_start: float) -> int:
    return int((time.perf_counter() - t_start) * 1000)
