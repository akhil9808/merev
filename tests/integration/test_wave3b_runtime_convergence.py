from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from core.learning.knowledge_contract import KnowledgeCandidate, Evidence
from core.evaluation.evaluation_record import EvaluationResult


SOURCE_TEXT = """
NEXORA_W3B_UNIQUE_SOURCE_TOKEN:
A runtime learning source can be normalized into source-grounded content.
The canonical learning path must preserve this exact source evidence.
"""


class RecordingPipeline:
    """
    Controlled replacement for core.learning.learning_pipeline.LearningPipeline.

    _store_learning() imports LearningPipeline locally, so the correct
    patch point is the canonical module itself.
    """

    calls = []

    def __init__(self, *args, **kwargs):
        self.extract_calls = []
        self.evaluate_calls = []
        self.stage_calls = []
        self.promotion_calls = []

        RecordingPipeline.calls.append(self)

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
        self.extract_calls.append(
            {
                "source_text": content,
                "source_type": source_type,
                "source_locator": source_locator,
                "source_url": source_url,
                "title": title,
                "metadata": metadata or {},
            }
        )

        evidence = Evidence(
            evidence_id="evidence-w3b-001",
            source_type=source_type,
            source_locator=source_locator,
            source_url=source_url,
            content_fingerprint="fingerprint-w3b-source",
            acquired_at="2026-09-15T00:00:00+00:00",
            extraction_method="wave3b-runtime-test",
            supporting_content=content,
            extraction_span="0:100",
            metadata={"test": True},
        )

        candidate = KnowledgeCandidate(
            candidate_id="candidate-w3b-001",
            claim=(
                "Normalized source content is preserved by "
                "the canonical learning seam."
            ),
            subject="canonical learning seam",
            evidence=(evidence,),
            source_type=source_type,
            source_locator=source_locator,
            source_url=source_url,
            content_fingerprint="fingerprint-w3b-source",
            acquired_at="2026-09-15T00:00:00+00:00",
            extraction_method="wave3b-runtime-test",
            extraction_confidence=0.70,
            metadata={
                "source_text_token": "NEXORA_W3B_UNIQUE_SOURCE_TOKEN"
            },
        )

        return [candidate]

    def evaluate_knowledge_candidates(
        self,
        candidates,
        *,
        existing_knowledge=None,
    ):
        self.evaluate_calls.append(
            {
                "candidates": list(candidates),
                "existing_knowledge": existing_knowledge,
            }
        )

        return [
            EvaluationResult(
                candidate_id=candidate.candidate_id,
                decision="accepted",
                evaluation_confidence=0.90,
                support_score=0.90,
                evidence_quality_score=1.0,
                contradiction_score=0.0,
                duplicate_score=0.0,
                reasons=("controlled runtime acceptance",),
                evaluator="wave3b-test",
                evaluated_at="2026-09-15T00:00:00+00:00",
                metadata={"test": True},
            )
            for candidate in candidates
        ]

    def stage_knowledge_candidates(
        self,
        candidates,
        evaluations=None,
    ):
        self.stage_calls.append(list(candidates))
        return ["candidate-w3b-001"]


@pytest.fixture
def patched_pipeline(monkeypatch):
    """
    Patch the symbol in the module that _store_learning imports from.

    This precisely mirrors Python's runtime resolution:
        from core.learning.learning_pipeline import LearningPipeline
    """

    import core.learning.learning_pipeline as learning_pipeline_module

    assert hasattr(
        learning_pipeline_module,
        "LearningPipeline",
    ), "Canonical learning module has no LearningPipeline symbol."

    original = learning_pipeline_module.LearningPipeline

    monkeypatch.setattr(
        learning_pipeline_module,
        "LearningPipeline",
        RecordingPipeline,
    )

    RecordingPipeline.calls.clear()

    yield

    # pytest restores the original symbol.


def _make_engine():
    from core.learning_engine import LearningEngine

    engine = object.__new__(LearningEngine)

    engine.knowledge_engine = SimpleNamespace(
        pending_learning=[],
        _save_pending_learning=lambda: None,
    )

    engine.logger = SimpleNamespace(
        info=lambda *a, **k: None,
        warning=lambda *a, **k: None,
        error=lambda *a, **k: None,
        debug=lambda *a, **k: None,
    )

    return engine


def test_store_learning_reaches_real_canonical_import_seam(
    patched_pipeline,
):
    engine = _make_engine()

    legacy_llm_lesson = (
        "The source states that normalized source records retain "
        "their original source locator and supporting content. "
        "The record can therefore be traced back to the source."
    )

    result = engine._store_learning(
        "github:test/repo",
        legacy_llm_lesson,
        SOURCE_TEXT,
    )

    assert result is True

    assert len(RecordingPipeline.calls) == 1

    pipeline = RecordingPipeline.calls[0]

    assert len(pipeline.extract_calls) == 1
    extraction = pipeline.extract_calls[0]

    # SOURCE CONTENT MUST reach the canonical extractor.
        # _store_learning() intentionally strips surrounding whitespace.
    # Verify semantic source preservation rather than incidental
    # leading/trailing formatting.
    assert extraction["source_text"] == SOURCE_TEXT.strip()
    assert "NEXORA_W3B_UNIQUE_SOURCE_TOKEN" in extraction["source_text"]
    assert "NEXORA_W3B_UNIQUE_SOURCE_TOKEN" in extraction["source_text"]

    # It must NOT substitute the legacy LLM lesson for source evidence.
    assert extraction["source_text"] != legacy_llm_lesson

    assert extraction["source_type"] == "github"
    assert extraction["source_url"] == "github:test/repo"
    assert extraction["title"] == "github:test/repo"

    # This is the critical runtime chain.
    assert len(pipeline.evaluate_calls) == 1
    assert len(pipeline.stage_calls) == 1

    candidate = pipeline.stage_calls[0][0]

    assert isinstance(candidate, KnowledgeCandidate)
    assert len(candidate.evidence) == 1
    assert isinstance(candidate.evidence[0], Evidence)

    assert candidate.evidence[0].supporting_content == SOURCE_TEXT.strip()
    assert "NEXORA_W3B_UNIQUE_SOURCE_TOKEN" in (
        candidate.evidence[0].supporting_content
    )

    # LLM lesson is metadata/context, not evidence.
    assert candidate.evidence[0].supporting_content != legacy_llm_lesson


def test_evaluation_result_reaches_staging(
    patched_pipeline,
):
    engine = _make_engine()

    result = engine._store_learning(
        "github:test/repo",
        (
            "The source states that normalized source records retain "
            "their original source locator and supporting content. "
            "The record can therefore be traced back to the source. "
        ) * 12,
        SOURCE_TEXT,
    )

    assert result is True

    pipeline = RecordingPipeline.calls[0]

    assert len(pipeline.evaluate_calls) == 1
    assert len(pipeline.stage_calls) == 1

    evaluation_input = pipeline.evaluate_calls[0]["candidates"]
    staged = pipeline.stage_calls[0]

    assert evaluation_input
    assert staged

    assert (
        evaluation_input[0].candidate_id
        == staged[0].candidate_id
    )


def test_store_learning_has_no_direct_legacy_pending_write(
    patched_pipeline,
):
    engine = _make_engine()

    result = engine._store_learning(
        "github:test/repo",
        (
            "The source states that normalized source records retain "
            "their original source locator and supporting content. "
            "The record can therefore be traced back to the source. "
        ) * 12,
        SOURCE_TEXT,
    )

    assert result is True

    # The legacy pending list must not be the persistence authority.
    assert engine.knowledge_engine.pending_learning == []


def test_store_learning_does_not_promote(
    patched_pipeline,
):
    engine = _make_engine()

    result = engine._store_learning(
        "github:test/repo",
        (
            "The source states that normalized source records retain "
            "their original source locator and supporting content. "
            "The record can therefore be traced back to the source. "
        ) * 12,
        SOURCE_TEXT,
    )

    assert result is True

    pipeline = RecordingPipeline.calls[0]

    assert len(pipeline.stage_calls) == 1
    assert pipeline.promotion_calls == []

    assert not hasattr(pipeline, "promote")
    assert not hasattr(pipeline, "approve_and_promote")


def test_all_four_legacy_callers_have_source_content_argument():
    import ast

    path = Path("core/learning_engine.py")
    tree = ast.parse(path.read_text(encoding="utf-8"))

    calls = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "_store_learning"
            ):
                calls.append(node)

    assert len(calls) == 4

    for call in calls:
        assert len(call.args) == 3, ast.unparse(call)
