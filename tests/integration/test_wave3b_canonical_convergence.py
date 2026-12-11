from __future__ import annotations

from types import SimpleNamespace
import ast
import importlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ENGINE_PATH = ROOT / "core" / "learning_engine.py"
SEMANTIC_PATH = ROOT / "core" / "learning" / "semantic_extractor.py"


# ============================================================
# Test doubles
# ============================================================

class RecordingPipeline:
    """
    Test double for the canonical LearningPipeline.

    This records the exact production handoff without touching
    MemoryHub, files, SQLite, Chroma, or persistent learning data.
    """

    calls = []

    def __init__(self):
        pass

    def extract_knowledge_candidates(
        self,
        *,
        source_type,
        source_locator,
        source_url,
        title,
        content,
        metadata=None,
    ):
        type(self).calls.append(
            {
                "source_type": source_type,
                "source_locator": source_locator,
                "source_url": source_url,
                "title": title,
                "content": content,
                "metadata": dict(metadata or {}),
            }
        )

        # Minimal candidate-like object accepted by the mocked
        # evaluation/staging methods below.
        return (
            {
                "candidate_id": f"candidate-{len(type(self).calls)}",
                "claim": "Observed implementation pattern",
                "subject": "test",
                "status": "candidate",
            },
        )

    def evaluate_knowledge_candidates(self, candidates, *, existing_knowledge=None):
        return tuple(
            SimpleNamespace(decision="accepted")
            for _ in candidates
        )

    def stage_knowledge_candidates(self, candidates, evaluations=None):
        return tuple(
            candidate["candidate_id"]
            for candidate in candidates
        )


# ============================================================
# Helpers
# ============================================================

def load_engine():
    module = importlib.import_module("core.learning_engine")
    return module


def patch_pipeline_import():
    """
    _store_learning imports LearningPipeline locally from
    core.learning.learning_pipeline.

    Therefore patch the canonical module, not core.learning_engine.
    """
    pipeline_module = importlib.import_module(
        "core.learning.learning_pipeline"
    )

    original = pipeline_module.LearningPipeline
    pipeline_module.LearningPipeline = RecordingPipeline

    return pipeline_module, original


def restore_pipeline(pipeline_module, original):
    pipeline_module.LearningPipeline = original


# ============================================================
# 1. Source-type convergence
# ============================================================

def test_github_source_type_is_preserved():
    module = load_engine()
    pipeline_module, original = patch_pipeline_import()

    try:
        RecordingPipeline.calls.clear()

        engine = module.LearningEngine()

        # Avoid legacy persistence and LLM activity.
        engine._compress_learning = lambda lesson: lesson

        result = engine._store_learning(
            "owner/repo",
            "Legacy GitHub extraction",
            "README and source code showing an execution loop.",
            source_type="github",
        )

        assert result is True

        call = RecordingPipeline.calls[-1]

        assert call["source_type"] == "github"
        assert call["source_locator"] == "owner/repo"
        assert call["content"] == (
            "README and source code showing an execution loop."
        )

    finally:
        restore_pipeline(pipeline_module, original)


def test_youtube_source_type_is_preserved():
    module = load_engine()
    pipeline_module, original = patch_pipeline_import()

    try:
        RecordingPipeline.calls.clear()

        engine = module.LearningEngine()
        engine._compress_learning = lambda lesson: lesson

        result = engine._store_learning(
            "youtube:abc123",
            "Legacy YouTube extraction",
            "Transcript explicitly describes iterative tool execution.",
            source_type="youtube",
        )

        assert result is True

        call = RecordingPipeline.calls[-1]

        assert call["source_type"] == "youtube"
        assert call["source_locator"] == "youtube:abc123"

    finally:
        restore_pipeline(pipeline_module, original)


def test_arxiv_source_type_is_preserved():
    module = load_engine()
    pipeline_module, original = patch_pipeline_import()

    try:
        RecordingPipeline.calls.clear()

        engine = module.LearningEngine()
        engine._compress_learning = lambda lesson: lesson

        result = engine._store_learning(
            "arxiv:1234.5678",
            "Legacy arXiv extraction",
            "Paper content explicitly describes a retrieval pipeline.",
            source_type="arxiv",
        )

        assert result is True

        call = RecordingPipeline.calls[-1]

        assert call["source_type"] == "arxiv"
        assert call["source_locator"] == "arxiv:1234.5678"

    finally:
        restore_pipeline(pipeline_module, original)


def test_web_source_type_is_preserved():
    module = load_engine()
    pipeline_module, original = patch_pipeline_import()

    try:
        RecordingPipeline.calls.clear()

        engine = module.LearningEngine()
        engine._compress_learning = lambda lesson: lesson

        result = engine._store_learning(
            "example.com/docs",
            "Legacy documentation extraction",
            "Documentation explicitly describes structured tool execution.",
            source_type="web",
        )

        assert result is True

        call = RecordingPipeline.calls[-1]

        assert call["source_type"] == "web"
        assert call["source_locator"] == "example.com/docs"

    finally:
        restore_pipeline(pipeline_module, original)


# ============================================================
# 2. Compression-length regression
# ============================================================

def test_short_but_valid_compressed_learning_is_not_rejected_by_length():
    module = load_engine()
    pipeline_module, original = patch_pipeline_import()

    try:
        RecordingPipeline.calls.clear()

        engine = module.LearningEngine()

        # 268 chars reproduces the previously observed failure mode.
        compressed = (
            "Architecture: iterative execution loop. "
            "Memory: retrieve relevant state before execution. "
            "Tool Calling: dispatch registered tools and feed results "
            "back into the loop. "
            "Orchestration: repeat until completion criteria are met. "
            "Avoid: assuming unavailable infrastructure."
        )

        assert len(compressed) < 300

        engine._compress_learning = lambda lesson: compressed

        result = engine._store_learning(
            "github.com/test/repo",
            "legacy extraction",
            "Source explicitly describes an iterative execution loop.",
            source_type="github",
        )

        assert result is True
        assert RecordingPipeline.calls

    finally:
        restore_pipeline(pipeline_module, original)


# ============================================================
# 3. Legacy extraction -> canonical metadata
# ============================================================

def test_legacy_extraction_reaches_canonical_pipeline_as_prior_hint():
    module = load_engine()
    pipeline_module, original = patch_pipeline_import()

    try:
        RecordingPipeline.calls.clear()

        engine = module.LearningEngine()

        legacy_lesson = (
            "Iterative tool execution loop: execute a tool, observe "
            "the result, and continue until the task is complete."
        )

        engine._compress_learning = lambda lesson: legacy_lesson

        source_content = (
            "The implementation executes a registered tool, observes "
            "the returned result, and continues the execution loop."
        )

        result = engine._store_learning(
            "owner/repo",
            legacy_lesson,
            source_content,
            source_type="github",
        )

        assert result is True

        call = RecordingPipeline.calls[-1]

        assert call["metadata"]["legacy_learning_engine"] is True
        assert (
            call["metadata"]["legacy_extracted_lesson"]
            == legacy_lesson
        )
        assert (
            call["metadata"]["legacy_extraction_role"]
            == "prior_hint_only"
        )

        # The actual source remains the content supplied to the
        # canonical extractor.
        assert call["content"] == source_content

    finally:
        restore_pipeline(pipeline_module, original)


# ============================================================
# 4. No direct pending_learning persistence
# ============================================================

def test_no_direct_pending_learning_append_in_learning_engine():
    text = ENGINE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(text)

    direct_writes = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        if not isinstance(node.func, ast.Attribute):
            continue

        if node.func.attr != "append":
            continue

        value = node.func.value

        if (
            isinstance(value, ast.Attribute)
            and value.attr == "pending_learning"
        ):
            direct_writes.append(node)

    assert not direct_writes


# ============================================================
# 5. Semantic evidence boundary
# ============================================================

def test_semantic_extractor_keeps_evidence_source_grounded():
    text = SEMANTIC_PATH.read_text(encoding="utf-8")

    assert "legacy_extracted_lesson" in text
    assert "PRIOR HINT" in text
    assert "prior_hint_block" in text

    # The evidence object must receive actual source content,
    # not the legacy LLM extraction.
    assert "supporting_content=content[:12000]" in text


# ============================================================
# 6. Promotion boundary
# ============================================================

def test_store_learning_contains_no_promotion_authority():
    text = ENGINE_PATH.read_text(encoding="utf-8")

    # _store_learning must converge into extraction/evaluation/staging,
    # not approve/promote knowledge.
    start = text.find("def _store_learning(")
    assert start >= 0

    next_def = text.find("\n    def ", start + 10)

    if next_def == -1:
        method = text[start:]
    else:
        method = text[start:next_def]

    lowered = method.lower()

    assert "approve_learning(" not in lowered
    assert "promote_learning(" not in lowered
    assert ".promote(" not in lowered


# ============================================================
# Expected count:
# 4 source types
# 1 compression regression
# 1 legacy hint
# 1 direct write
# 1 evidence boundary
# 1 promotion boundary
# ============================================================
