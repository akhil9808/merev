"""
Nexora AI OS Ã¢â‚¬â€ Learning / LearningPipeline
===========================================
Central orchestrator for the Nexora learning system.

Pipeline stages
---------------
  1. NORMALIZE   Ã¢â‚¬â€ ContentNormalizer converts raw connector dicts to
                   NormalizedContent (canonical schema)
  2. DEDUPLICATE Ã¢â‚¬â€ SourceTracker checks content hash against known hashes
  3. CHUNK       Ã¢â‚¬â€ NormalizedContent.chunks prepared (done by normalizer)
  4. BUILD RECORD Ã¢â‚¬â€ Assemble a pseudo-FileAnalysisResult compatible with
                    the existing MemoryPipeline.index_from_analysis()
  5. INDEX       Ã¢â‚¬â€ MemoryPipeline indexes the record into SQLite + ChromaDB
  6. TRACK       Ã¢â‚¬â€ SourceTracker records provenance

Design decisions
----------------
* The existing MemoryPipeline is the single write path to SQLite/ChromaDB.
  LearningPipeline does NOT call MemoryIndexer or VectorStore directly.
  This preserves the existing architecture contract.

* FileAnalysisResult-compatible bridge objects are used so MemoryPipeline
  can index knowledge sources exactly as it indexes local files Ã¢â‚¬â€ no code
  changes required to MemoryPipeline, MemoryIndexer, or VectorStore.

* Content is stored as a synthetic "virtual file" with a URI-based path:
    nexora://github/owner__repo
    nexora://youtube/VIDEO_ID
    nexora://web/sha256_of_url
    nexora://browser/sha256_of_url
  This path is the unique record identifier in MemoryIndexer.

* All errors are caught here Ã¢â‚¬â€ nothing propagates to KnowledgeIngestor.

* This module does not contain any HTTP or file-system IO.
"""

from __future__ import annotations
from config import get_config

import os


import hashlib
import time
from dataclasses import dataclass, field
import threading
from typing import Optional

DEFAULT_INGESTION_BATCH_SIZE = int(os.environ.get("MEREV_INGESTION_BATCH_SIZE", "8"))
DEFAULT_MAX_CONCURRENT_INGESTION = int(os.environ.get("MEREV_MAX_CONCURRENT_INGESTION", "1"))
_INGESTION_SEMAPHORE = threading.BoundedSemaphore(max(1, DEFAULT_MAX_CONCURRENT_INGESTION))


@dataclass
class PipelineResult:

    success: bool = False

    source_type: str = ""

    source_url: str = ""

    title: str = ""

    category: str = ""

    chunk_count: int = 0

    skipped: bool = False

    skip_reason: str = ""

    error: str = ""

    content_hash: str = ""

    memory_record_id: str = ""

    # Semantic knowledge candidates staged during this pipeline execution.
    # Empty for non-success/failure paths and for sources with no semantic
    # candidates. This is completion metadata only; promotion remains owned
    # by the downstream governance boundary.
    semantic_staged_ids: tuple = ()


# ---------------------------------------------------------------------------
# PSEUDO-ANALYSIS RESULT
# ---------------------------------------------------------------------------
# MemoryPipeline.index_from_analysis() expects a FileAnalysisResult object
# from core.file_intelligence.analyzer.  We create a lightweight duck-type
# that satisfies the subset of attributes MemoryPipeline reads.
#
# Attribute map (what MemoryPipeline/MemoryIndexer reads):
#   file_metadata.file_path
#   file_metadata.file_name
#   file_metadata.file_hash
#   file_metadata.file_size
#   file_metadata.extension
#   file_metadata.mime_type
#   analysis.title
#   analysis.summary
#   analysis.category
#   analysis.keywords      (list[str])
#   analysis.tags          (list[str])
#   analysis.author
#   analysis.confidence
#   text_content           (str Ã¢â‚¬â€ full text, used for embedding)
# ---------------------------------------------------------------------------

class _FakeMeta:
    """Duck-type for FileMetadata."""

    def __init__(
        self,
        file_path: str,
        file_name: str,
        file_hash: str,
        file_size: int,
    ):
        self.file_path  = file_path
        self.file_name  = file_name
        self.file_hash  = file_hash
        self.file_size  = file_size
        self.extension  = ".knowledge"
        self.mime_type  = "text/plain"
        self.created_at = time.time()
        self.modified_at = time.time()


class _FakeAnalysis:
    """Duck-type for FileAnalysis."""

    def __init__(
        self,
        title:    str,
        summary:  str,
        category: str,
        keywords: list,
        tags:     list,
        author:   str,
    ):
        self.title      = title
        self.summary    = summary
        self.category   = category
        self.keywords   = keywords or []
        self.tags       = tags or []
        self.author     = author
        self.confidence = 0.9
        self.entities   = []
        self.template_id = None
        self.suggested_path = None


class _FakeAnalysisResult:
    """
    Duck-type for FileAnalysisResult.
    Satisfies the contract expected by MemoryPipeline.index_from_analysis().
    """

    def __init__(
        self,
        file_path:    str,
        file_name:    str,
        file_hash:    str,
        file_size:    int,
        title:        str,
        summary:      str,
        category:     str,
        keywords:     list,
        tags:         list,
        author:       str,
        text_content: str,
    ):
        self.file_metadata = _FakeMeta(
            file_path=file_path,
            file_name=file_name,
            file_hash=file_hash,
            file_size=file_size,
        )
        self.analysis     = _FakeAnalysis(
            title=title,
            summary=summary,
            category=category,
            keywords=keywords,
            tags=tags,
            author=author,
        )
        self.text_content = text_content
        self.title = title
        self.summary = summary
        self.category = category
        self.main_topic = category
        self.keywords = keywords
        self.tags = tags
        self.ocr_text     = ""
        self.ocr_confidence = 0.0
        self.success      = True
        self.error        = ""
        self.subcategories = []
        self.confidence = 0.95
        self.processing_time_ms = 0
        self.language = "en"
        self.sentiment = "neutral"
        self.embedding_model = "knowledge_ingestion"
        # -------------------------------------------------
        # Full compatibility fields for MemoryPipeline
        # -------------------------------------------------

        self.people = []
        self.organizations = []
        self.locations = []
        self.emails = []
        self.urls = []
        self.phone_numbers = []
        self.dates = []

        self.detected_objects = []
        self.detected_faces = []
        self.detected_text_regions = []

        self.document_type = category
        self.language_confidence = 1.0

        self.classification_labels = [category]
        self.related_topics = keywords or []

        self.duplicate_of = None
        self.relationships = []

        self.vector_ids = []
        self.embedding_ids = []

        self.is_sensitive = False
        self.requires_review = False

        self.processing_notes = []

    # ---------------------------------------------------------
    # FALLBACK ATTRIBUTE HANDLER
    # ---------------------------------------------------------

    def __getattr__(self, name):
        """
        MemoryPipeline and MemoryIndexer sometimes access optional
        attributes directly. Instead of failing ingestion for every
        newly discovered optional field, return safe defaults.

        This makes the fake analysis result resilient and fully
        duck-type compatible with evolving FileAnalysisResult schemas.
        """

        default_none_fields = {
            "date_relevant",
            "expires_at",
            "review_status",
            "risk_level",
            "sensitivity_level",
            "geo_location",
            "camera_model",
            "device_id",
            "template_match",
            "duplicate_score",
            "ocr_engine",
            "source_device",
            "author_email",
        }

        default_list_fields = {
            "entities",
            "topics",
            "labels",
            "related_files",
            "attachments",
            "citations",
            "references",
        }

        default_bool_fields = {
            "is_archived",
            "is_encrypted",
            "contains_pii",
            "contains_faces",
            "contains_code",
        }

        if name in default_none_fields:
            return None

        if name in default_list_fields:
            return []

        if name in default_bool_fields:
            return False

        # Final universal fallback
        return None

# ---------------------------------------------------------------------------
# LEARNING PIPELINE
# ---------------------------------------------------------------------------

def _has_substantive_source_material(
    source_type: str,
    raw: dict,
) -> bool:
    """
    Return True only when the source payload contains source-bearing material.

    Metadata such as a title, channel name, thumbnail URL, repository name,
    or web meta description is not sufficient by itself for semantic learning.
    This gate affects only semantic learning; canonical document indexing
    remains unchanged.
    """
    source_type = (source_type or "").strip().lower()
    raw = raw or {}

    if source_type == "youtube":
        transcript = str(raw.get("transcript_text", "") or "").strip()
        if transcript:
            return True

        for chunk in raw.get("transcript_chunks", []) or []:
            if isinstance(chunk, dict):
                text = str(chunk.get("text", "") or "").strip()
            else:
                text = str(chunk or "").strip()

            if text:
                return True

        return False

    if source_type == "web":
        return bool(
            str(raw.get("body_text", "") or "").strip()
            or str(raw.get("content", "") or "").strip()
        )

    if source_type == "github":
        if str(raw.get("readme_text", "") or "").strip():
            return True

        for snippet in raw.get("code_snippets", []) or []:
            if isinstance(snippet, dict):
                if str(snippet.get("content", "") or "").strip():
                    return True

        return False

    return bool(
        str(raw.get("full_text", "") or "").strip()
        or str(raw.get("text", "") or "").strip()
        or str(raw.get("content", "") or "").strip()
        or str(raw.get("body_text", "") or "").strip()
    )


class LearningPipeline:
    def evaluate_knowledge_candidates(
        self,
        candidates,
        *,
        existing_knowledge=None,
    ):
        """
        Evaluate candidates with the existing evaluator and, when a
        canonical semantic specification exists for the candidate's
        source type, apply the governed semantic completeness gate.

        Unsupported source types preserve the existing evaluator result.
        The semantic gate changes only the final decision; evaluator
        numeric scores remain untouched.
        """
        from core.evaluation.evaluator import CandidateEvaluator
        from core.evaluation.semantic_evaluation_adapter import (
            SemanticEvaluationAdapter,
        )
        from core.knowledge.semantic_completeness import (
            FactSpec,
            SemanticCompletenessEngine,
        )
        from core.knowledge.semantic_specifications import (
            DEFAULT_SEMANTIC_SPECIFICATION_REGISTRY,
        )

        evaluator = CandidateEvaluator()
        adapter = SemanticEvaluationAdapter()

        results = []

        for candidate in candidates:

            evaluation = evaluator.evaluate(
                candidate,
                existing_knowledge=existing_knowledge,
            )

            specification = (
                DEFAULT_SEMANTIC_SPECIFICATION_REGISTRY.select(
                    source_type=candidate.source_type,
                )
            )

            # No canonical semantic contract exists for this source type.
            # Preserve the pre-existing evaluator behavior.
            if specification is None:
                results.append(evaluation)
                continue

            # Existing Evidence.supporting_content is the canonical
            # source-grounding transport. Do not alter the knowledge
            # contract or introduce a second source-content field.
            source_parts = []

            for evidence in candidate.evidence:

                supporting_content = (
                    evidence.supporting_content
                )

                if supporting_content:
                    source_parts.append(
                        supporting_content
                    )

            source = "\n".join(
                source_parts
            )

            engine = SemanticCompletenessEngine(
                fact_specs=tuple(
                    FactSpec(
                        name=fact.name,
                        positive_patterns=tuple(
                            fact.positive_patterns
                        ),
                        negative_patterns=tuple(
                            fact.negative_patterns
                        ),
                        weight=fact.weight,
                    )
                    for fact in specification.facts
                )
            )

            semantic_result = engine.classify(
                source,
                candidate.claim,
                provenance=tuple(
                    candidate.source_locator
                    for _ in candidate.evidence
                ),
                evidence=tuple(
                    evidence.supporting_content
                    for evidence in candidate.evidence
                    if evidence.supporting_content
                ),
                external_signals={},
            )

            evaluation = adapter.apply(
                evaluation,
                semantic_result=semantic_result,
            )

            results.append(evaluation)

        return tuple(results)

    def evaluate_and_stage_knowledge_candidates(
        self,
        candidates,
        *,
        existing_knowledge=None,
    ):
        """
        Evaluate candidates and stage them for review.

        IMPORTANT:
        - accepted candidates are staged
        - needs_review candidates are staged
        - rejected candidates are NOT staged
        - nothing is approved or promoted
        """

        evaluations = self.evaluate_knowledge_candidates(
            candidates,
            existing_knowledge=existing_knowledge,
        )

        accepted_or_review = []

        for candidate, evaluation in zip(
            candidates,
            evaluations,
        ):
            if evaluation.decision in (
                "accepted",
                "needs_review",
            ):
                accepted_or_review.append(candidate)

        staged_ids = self.stage_knowledge_candidates(
            tuple(accepted_or_review),
            evaluations=tuple(
                evaluation
                for candidate, evaluation in zip(
                    candidates,
                    evaluations,
                )
                if evaluation.decision in (
                    "accepted",
                    "needs_review",
                )
            ),
        )

        return (
            evaluations,
            staged_ids,
        )
    def extract_knowledge_candidates(
        self,
        *,
        source_type: str,
        source_locator: str,
        source_url: str,
        title: str,
        content: str,
        metadata: dict | None = None,
    ):
        """
        Canonical semantic-learning seam.

        This is deliberately extraction-only. Persistence and approval remain
        separate concerns.
        """
        from core.learning.semantic_extractor import SemanticKnowledgeExtractor

        extractor = SemanticKnowledgeExtractor()

        return extractor.extract(
            source_type=source_type,
            source_locator=source_locator,
            source_url=source_url,
            title=title,
            content=content,
            metadata=metadata,
        )

    def stage_knowledge_candidates(
        self,
        candidates,
        evaluations=None,
    ):
        """
        Stage validated candidates through the canonical MemoryHub boundary.

        EvaluationResult is carried alongside each candidate so the durable
        pending-learning record preserves the evaluation evidence needed by
        the downstream promotion gate.

        Extraction confidence and evaluation confidence remain separate.

        Only candidates evaluated as ``accepted`` receive a
        ``confidence_score`` suitable for the existing 0-100 promotion gate.
        ``needs_review`` candidates retain their evaluation confidence but do
        not become automatically promotion-eligible.
        """
        hub = self._memory_hub
        if hub is None:
            from core.memory_hub import MemoryHub
            hub = MemoryHub(
                storage_root=self._storage_root
            )

        evaluation_by_candidate_id = {}

        if evaluations is not None:
            for evaluation in evaluations:
                evaluation_by_candidate_id[
                    evaluation.candidate_id
                ] = evaluation

        staged = []

        for candidate in candidates:
            evaluation = evaluation_by_candidate_id.get(
                candidate.candidate_id
            )

            item = {
                "candidate_id": candidate.candidate_id,
                "lesson": candidate.claim,
                "claim": candidate.claim,
                "subject": candidate.subject,
                "goal": candidate.subject,
                "source": candidate.source_type,
                "source_type": candidate.source_type,
                "source_url": candidate.source_url,
                "source_locator": candidate.source_locator,
                "content_fingerprint": candidate.content_fingerprint,
                "acquired_at": candidate.acquired_at,
                "extraction_method": candidate.extraction_method,
                "extraction_confidence": candidate.extraction_confidence,
                "metadata": dict(candidate.metadata or {}),
                "evaluation_metadata": (
                    dict(evaluation.metadata or {})
                    if evaluation is not None
                    else {}
                ),
                "evaluation_confidence": (
                    evaluation.evaluation_confidence
                    if evaluation is not None
                    else None
                ),
                "evaluation_decision": (
                    evaluation.decision
                    if evaluation is not None
                    else None
                ),
                "evaluation_reasons": (
                    list(evaluation.reasons)
                    if evaluation is not None
                    else []
                ),
                "confidence_score": (
                    evaluation.evaluation_confidence * 100.0
                    if evaluation is not None
                    else 0.0
                ),
                "evidence_ids": list(candidate.evidence_ids),
                "evidence": [e.to_dict() for e in candidate.evidence],
                "status": "pending_review",
                "provenance": {
                    "candidate_id": candidate.candidate_id,
                    "evidence_ids": list(candidate.evidence_ids),
                    "source_locator": candidate.source_locator,
                    "evaluation_confidence": (
                        evaluation.evaluation_confidence
                        if evaluation is not None
                        else None
                    ),
                    "evaluation_decision": (
                        evaluation.decision
                        if evaluation is not None
                        else None
                    ),
                },
            }

            hub.stage_learning(item)
            staged.append(candidate.candidate_id)

        return tuple(staged)
    """
    Orchestrates the ingestion of normalized external content into Nexora.

    Called exclusively by KnowledgeIngestor Ã¢â‚¬â€ not for direct use by other
    parts of the system.
    """

    def __init__(
        self,
        normalizer=None,
        tracker=None,
        memory_pipeline=None,
        memory_hub=None,
        storage_root=None,
    ):
        # Resolve storage precedence:
        #   1. explicit storage_root
        #   2. supplied MemoryHub storage root
        #   3. NEXORA_DATA_DIR for isolated/runtime environments
        #   4. existing default behavior
        if storage_root is None and memory_hub is not None:
            storage_root = getattr(memory_hub, "_storage_root", None)

        if storage_root is None:
            storage_root = get_config("memory.data_dir", None)
        if storage_root:
            storage_root = str(storage_root)

        # Lazy-import to avoid circular imports at module load time
        if normalizer is None:
            from core.learning.content_normalizer import ContentNormalizer
            normalizer = ContentNormalizer()

        self._storage_root = (
            str(storage_root)
            if storage_root is not None
            else None
        )

        if tracker is None:
            from core.learning.source_tracker import SourceTracker

            if self._storage_root is not None:
                from pathlib import Path
                tracker = SourceTracker(
                    db_path=str(
                        Path(self._storage_root)
                        / "nexora_sources.db"
                    )
                )
            else:
                tracker = SourceTracker()

        if memory_pipeline is None:
            from core.memory.memory_pipeline import MemoryPipeline
            memory_pipeline = MemoryPipeline(
                storage_root=self._storage_root
            )

        self._normalizer = normalizer
        self._tracker    = tracker
        self._pipeline   = memory_pipeline
        self._memory_hub = memory_hub

        print("[LearningPipeline] Ready")

    # ---------------------------------------------------------
    # PROCESS
    # ---------------------------------------------------------

    def process(
        self,
        source_type: str,
        source_url:  str,
        raw:         dict,
        force:       bool = False,
    ):
        """
        Normalize, deduplicate, and index a raw content dict.

        Parameters
        ----------
        source_type : "github" | "youtube" | "web" | "browser"
        source_url  : Canonical URL
        raw         : Raw dict from a source connector
        force       : Skip deduplication check

        Returns
        -------
        PipelineResult (from knowledge_ingestor module)
        """
        from core.runtime.resource_lifecycle import get_lifecycle_registry

        with get_lifecycle_registry().admitted_operation(
            operation="learning_pipeline_ingest",
            estimated_ram_mb=120.0,
            priority="low",
        ) as lease:
            if not lease.admitted:
                return PipelineResult(
                    source_type=source_type,
                    source_url=source_url,
                    skipped=True,
                    skip_reason=f"deferred_memory_pressure: {lease.reason}",
                )

            with _INGESTION_SEMAPHORE:
                return self._process_admitted(
                    source_type=source_type,
                    source_url=source_url,
                    raw=raw,
                    force=force,
                )

    def _process_admitted(
        self,
        source_type: str,
        source_url:  str,
        raw:         dict,
        force:       bool = False,
    ):
        
        # Ã¢â€â‚¬Ã¢â€â‚¬ Stage 1: Normalize Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
        try:
            content = self._normalizer.normalize(source_type, raw)
        except Exception as e:
            return PipelineResult(
                source_type=source_type,
                source_url=source_url,
                error=f"Normalization failed: {e}",
            )

        # Propagate source_url from raw if normalizer left it empty
        if not content.source_url:
            content.source_url = source_url

        # Ã¢â€â‚¬Ã¢â€â‚¬ Stage 2: Deduplication Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
        if not force and self._tracker.has_been_ingested(
            content.source_url, content.content_hash
        ):
            return PipelineResult(
                source_type  = source_type,
                source_url   = content.source_url,
                title        = content.title,
                skipped      = True,
                skip_reason  = "Content hash unchanged since last ingestion",
                content_hash = content.content_hash,
            )

        # Ã¢â€â‚¬Ã¢â€â‚¬ Stage 3: Build virtual file path Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
        virtual_path = self._build_virtual_path(source_type, content)

        # Ã¢â€â‚¬Ã¢â€â‚¬ Stage 4: Build pseudo-FileAnalysisResult Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
        analysis_result = _FakeAnalysisResult(
            file_path    = virtual_path,
            file_name    = self._safe_filename(content.title, source_type),
            file_hash    = content.content_hash,
            file_size    = len(content.full_text.encode("utf-8")),
            title        = content.title,
            summary      = content.summary,
            category     = content.category,
            keywords     = content.keywords,
            tags         = content.tags + [source_type, "external_knowledge"],
            author       = content.author,
            text_content = content.full_text,
        )

        # Ã¢â€â‚¬Ã¢â€â‚¬ Stage 5: Index via MemoryPipeline Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
        try:
            pipeline_result = self._pipeline.index_from_analysis(
                analysis_result,
                ocr_text="",
                ocr_confidence=0.0,
            )
        except Exception as e:
            # Record failure in tracker for audit trail
            self._tracker.record_ingestion(
                source_type   = source_type,
                source_url    = content.source_url,
                content_hash  = content.content_hash,
                title         = content.title,
                chunk_count   = len(content.chunks),
                status        = "failed",
                error_message = str(e),
                author        = content.author,
                category      = content.category,
            )
            return PipelineResult(
                source_type  = source_type,
                source_url   = content.source_url,
                title        = content.title,
                error        = f"Indexing failed: {e}",
                content_hash = content.content_hash,
            )

        indexed_ok = getattr(pipeline_result, "success", False)
        error_msg  = getattr(pipeline_result, "error", "") or ""

        # Ã¢â€â‚¬Ã¢â€â‚¬ Stage 6: Track provenance Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
        self._tracker.record_ingestion(
            source_type      = source_type,
            source_url       = content.source_url,
            content_hash     = content.content_hash,
            title            = content.title,
            chunk_count     = len(content.chunks),
            status           = "success" if indexed_ok else "failed",
            error_message    = error_msg,
            memory_record_id = getattr(pipeline_result, "record_id", ""),
            author           = content.author,
            category         = content.category,
            extra_meta       = content.metadata,
        )

        # â”€â”€ Stage 7: Semantic knowledge learning â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        #
        # Document indexing above remains the canonical durable document path.
        # Semantic learning is an additional auditable path:
        #
        #   NormalizedContent
        #       -> KnowledgeCandidate
        #       -> Evidence
        #       -> EvaluationResult
        #       -> MemoryHub.stage_learning()
        #
        # Extraction/evaluation failure must not invalidate a successful
        # document ingestion. This preserves the existing MemoryPipeline
        # contract while making semantic learning reachable from the actual
        # canonical process() path.
        semantic_candidates = ()
        semantic_evaluations = ()
        semantic_staged_ids = ()

        has_source_material = _has_substantive_source_material(
            source_type,
            raw,
        )

        if not has_source_material:
            print(
                "[LearningPipeline] Semantic learning skipped | "
                "insufficient source material"
            )
        else:
            try:
                semantic_candidates = self.extract_knowledge_candidates(
                    source_type=source_type,
                    source_locator=content.source_url or source_url,
                    source_url=content.source_url or source_url,
                    title=content.title,
                    content=content.full_text,
                    metadata={
                        **dict(content.metadata or {}),
                        "content_hash": content.content_hash,
                        "chunk_count": len(content.chunks),
                        "memory_record_id": getattr(
                            pipeline_result,
                            "record_id",
                            "",
                        ),
                    },
                )

                if semantic_candidates:
                    semantic_evaluations = self.evaluate_knowledge_candidates(
                        semantic_candidates
                    )

                    accepted_or_review = tuple(
                        candidate
                        for candidate, evaluation in zip(
                            semantic_candidates,
                            semantic_evaluations,
                        )
                        if evaluation.decision in (
                            "accepted",
                            "needs_review",
                        )
                    )

                    if accepted_or_review:
                        semantic_staged_ids = (
                        self.stage_knowledge_candidates(
                            accepted_or_review,
                            evaluations=tuple(
                                evaluation
                                for candidate, evaluation in zip(
                                    semantic_candidates,
                                    semantic_evaluations,
                                )
                                if evaluation.decision in (
                                    "accepted",
                                    "needs_review",
                                )
                            ),
                        )
                        )

                print(
                    "[LearningPipeline] Semantic learning | "
                    f"candidates={len(semantic_candidates)} | "
                    f"evaluations={len(semantic_evaluations)} | "
                    f"staged={len(semantic_staged_ids)}"
                )

            except Exception as semantic_error:
                # Semantic learning is intentionally isolated from successful
                # document indexing. The failure is observable but does not
                # convert a successfully indexed source into an ingestion failure.
                print(
                    "[LearningPipeline] Semantic learning failed | "
                    f"{semantic_error}"
                )

        # â”€â”€ Stage 8: Return existing public pipeline contract â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        if not indexed_ok:
            return PipelineResult(
                source_type  = source_type,
                source_url   = content.source_url,
                title        = content.title,
                error        = error_msg or "MemoryPipeline returned failure",
                content_hash = content.content_hash,
            )

        title_preview = repr(content.title)[:60]

        print(
            f"[LearningPipeline] Indexed [{source_type}] "
            f"{title_preview} Ã¢â‚¬â€ "
            f"{len(content.chunks)} chunks"
        )

        return PipelineResult(
            success          = True,
            source_type      = source_type,
            source_url       = content.source_url,
            title            = content.title,
            category         = content.category,
            chunk_count      = len(content.chunks),
            content_hash       = content.content_hash,
            memory_record_id   = getattr(pipeline_result, "record_id", ""),
            semantic_staged_ids = tuple(semantic_staged_ids),
        )

    # ---------------------------------------------------------
    # VIRTUAL PATH BUILDER
    # ---------------------------------------------------------

    def _build_virtual_path(self, source_type: str, content) -> str:
        """
        Build a stable virtual file path for MemoryIndexer.

        Format: nexora://{source_type}/{url_hash}
        This path is the MemoryRecord.file_path Ã¢â‚¬â€ it must be stable
        so that re-ingestion updates rather than duplicates the record.
        """
        url_hash = hashlib.sha256(
            content.source_url.encode("utf-8")
        ).hexdigest()[:24]

        return f"nexora://{source_type}/{url_hash}"

    # ---------------------------------------------------------
    # SAFE FILENAME
    # ---------------------------------------------------------

    def _safe_filename(self, title: str, source_type: str) -> str:
        """
        Convert a title to a safe file name for display in the memory index.
        """
        import re
        if not title:
            return f"{source_type}_knowledge.txt"

        # Replace non-alphanumeric characters with underscores
        safe = re.sub(r"[^\w\s\-]", "", title)
        safe = re.sub(r"[\s]+", "_", safe).strip("_")
        safe = safe[:80]   # Cap length

        return f"{safe}.knowledge" if safe else f"{source_type}_knowledge.txt"

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "normalizer": self._normalizer.summary(),
            "tracker":    self._tracker.summary(),
        }
