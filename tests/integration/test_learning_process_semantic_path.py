from __future__ import annotations

from dataclasses import dataclass

from core.learning.learning_pipeline import LearningPipeline


@dataclass
class FakeNormalizedContent:
    source_type: str = "web"
    source_url: str = "https://example.test/nexora"
    title: str = "Nexora Runtime Source"
    summary: str = "Controlled runtime source"
    category: str = "technology"
    keywords: list[str] | None = None
    tags: list[str] | None = None
    author: str = ""
    full_text: str = (
        "The system uses an iterative tool execution loop where the "
        "result of one tool invocation becomes input to the next step."
    )
    chunks: list[str] | None = None
    content_hash: str = "runtime-content-hash"
    metadata: dict | None = None

    def __post_init__(self):
        if self.keywords is None:
            self.keywords = ["tool", "execution"]

        if self.tags is None:
            self.tags = ["runtime"]

        if self.chunks is None:
            self.chunks = [self.full_text]

        if self.metadata is None:
            self.metadata = {"test": True}


@dataclass
class FakePipelineResult:
    success: bool = True
    record_id: str = "memory-runtime-001"
    error: str = ""


class FakeNormalizer:
    def normalize(self, source_type, raw):
        return FakeNormalizedContent(
            source_type=source_type,
            source_url=raw.get(
                "source_url",
                "https://example.test/nexora",
            ),
            title=raw.get(
                "title",
                "Nexora Runtime Source",
            ),
            # Deliberately ignore raw["content"] here.  This fixture must
            # model a normalization boundary so the acceptance test proves
            # process() forwards NormalizedContent.full_text rather than the
            # raw connector payload.
            full_text=FakeNormalizedContent.full_text,
        )

    def summary(self):
        return {"test": True}


class FakeTracker:
    def __init__(self):
        self.records = []

    def has_been_ingested(self, source_url, content_hash):
        return False

    def record_ingestion(self, **kwargs):
        self.records.append(kwargs)


class FakeMemoryPipeline:
    def __init__(self):
        self.calls = []

    def index_from_analysis(
        self,
        analysis_result,
        ocr_text="",
        ocr_confidence=0.0,
    ):
        self.calls.append(analysis_result)
        return FakePipelineResult()


def make_pipeline(monkeypatch):
    pipeline = LearningPipeline(
        normalizer=FakeNormalizer(),
        tracker=FakeTracker(),
        memory_pipeline=FakeMemoryPipeline(),
    )

    # Deterministic semantic extraction boundary.
    def fake_extract(
        *,
        source_type,
        source_locator,
        source_url,
        title,
        content,
        metadata,
    ):
        from core.learning.knowledge_contract import (
            Evidence,
            KnowledgeCandidate,
        )

        evidence = Evidence(
            evidence_id="ev-process-runtime-001",
            source_type=source_type,
            source_locator=source_locator,
            source_url=source_url,
            content_fingerprint="runtime-content-hash",
            acquired_at="2026-09-15T00:00:00+00:00",
            extraction_method="controlled_runtime_test",
            supporting_content=content,
            extraction_span=None,
            metadata=metadata,
        )

        return (
            KnowledgeCandidate(
                candidate_id="kc-process-runtime-001",
                claim=(
                    "The system uses an iterative tool execution loop "
                    "where one tool result feeds the next step."
                ),
                subject="tool execution",
                evidence=(evidence,),
                source_type=source_type,
                source_locator=source_locator,
                source_url=source_url,
                content_fingerprint="runtime-content-hash",
                acquired_at="2026-09-15T00:00:00+00:00",
                extraction_method="controlled_runtime_test",
                extraction_confidence=0.70,
                metadata=metadata,
                status="candidate",
            ),
        )

    def fake_evaluate(candidates):
        from core.evaluation.evaluation_record import EvaluationResult

        return tuple(
            EvaluationResult(
                candidate_id=candidate.candidate_id,
                decision="accepted",
                evaluation_confidence=0.91,
                support_score=0.90,
                evidence_quality_score=1.0,
                contradiction_score=0.0,
                duplicate_score=0.0,
                reasons=("controlled_runtime_acceptance",),
                evaluator="controlled_runtime_test",
                evaluated_at="2026-09-15T00:00:00+00:00",
                metadata={},
            )
            for candidate in candidates
        )

    staged = []

    def fake_stage(candidates, evaluations=None):
        staged.extend(candidates)
        return tuple(
            candidate.candidate_id
            for candidate in candidates
        )

    monkeypatch.setattr(
        pipeline,
        "extract_knowledge_candidates",
        fake_extract,
    )

    monkeypatch.setattr(
        pipeline,
        "evaluate_knowledge_candidates",
        fake_evaluate,
    )

    monkeypatch.setattr(
        pipeline,
        "stage_knowledge_candidates",
        fake_stage,
    )

    return pipeline, staged


def test_process_reaches_semantic_learning_after_indexing(monkeypatch):
    pipeline, staged = make_pipeline(monkeypatch)

    result = pipeline.process(
        source_type="web",
        source_url="https://example.test/nexora",
        raw={
            "source_url": "https://example.test/nexora",
            "title": "Nexora Runtime Source",
            "content": (
                "The system uses an iterative tool execution loop where "
                "the result of one tool invocation becomes input to the "
                "next step."
            ),
        },
        force=True,
    )

    assert result.success is True

    # Existing document indexing still succeeded.
    assert len(pipeline._pipeline.calls) == 1

    # New semantic path was actually reached.
    assert len(staged) == 1
    assert staged[0].candidate_id == "kc-process-runtime-001"


def test_process_preserves_index_success_if_semantic_learning_fails(
    monkeypatch,
):
    pipeline = LearningPipeline(
        normalizer=FakeNormalizer(),
        tracker=FakeTracker(),
        memory_pipeline=FakeMemoryPipeline(),
    )

    def fail_extract(**_kwargs):
        raise RuntimeError("controlled semantic failure")

    monkeypatch.setattr(
        pipeline,
        "extract_knowledge_candidates",
        fail_extract,
    )

    result = pipeline.process(
        source_type="github",
        source_url="https://github.com/example/nexora",
        raw={
            "source_url": "https://github.com/example/nexora",
            "title": "Nexora",
            "content": "Controlled repository content.",
        },
        force=True,
    )

    assert result.success is True
    assert len(pipeline._pipeline.calls) == 1


def test_process_semantic_path_uses_normalized_source_content(
    monkeypatch,
):
    pipeline, staged = make_pipeline(monkeypatch)

    captured = {}

    def capture_extract(**kwargs):
        captured.update(kwargs)

        # Reuse deterministic candidate generation.
        from core.learning.knowledge_contract import (
            Evidence,
            KnowledgeCandidate,
        )

        evidence = Evidence(
            evidence_id="ev-normalized-runtime-001",
            source_type=kwargs["source_type"],
            source_locator=kwargs["source_locator"],
            source_url=kwargs["source_url"],
            content_fingerprint="runtime-content-hash",
            acquired_at="2026-09-15T00:00:00+00:00",
            extraction_method="controlled_runtime_test",
            supporting_content=kwargs["content"],
            extraction_span=None,
            metadata=kwargs["metadata"],
        )

        return (
            KnowledgeCandidate(
                candidate_id="kc-normalized-runtime-001",
                claim=(
                    "The normalized source content reaches semantic "
                    "extraction before learning is staged."
                ),
                subject="canonical learning",
                evidence=(evidence,),
                source_type=kwargs["source_type"],
                source_locator=kwargs["source_locator"],
                source_url=kwargs["source_url"],
                content_fingerprint="runtime-content-hash",
                acquired_at="2026-09-15T00:00:00+00:00",
                extraction_method="controlled_runtime_test",
                extraction_confidence=0.70,
                metadata=kwargs["metadata"],
                status="candidate",
            ),
        )

    monkeypatch.setattr(
        pipeline,
        "extract_knowledge_candidates",
        capture_extract,
    )

    def accept(candidates):
        from core.evaluation.evaluation_record import EvaluationResult

        return tuple(
            EvaluationResult(
                candidate_id=candidate.candidate_id,
                decision="accepted",
                evaluation_confidence=0.90,
                support_score=0.90,
                evidence_quality_score=1.0,
                contradiction_score=0.0,
                duplicate_score=0.0,
                reasons=("test",),
                evaluator="test",
                evaluated_at="2026-09-15T00:00:00+00:00",
                metadata={},
            )
            for candidate in candidates
        )

    monkeypatch.setattr(
        pipeline,
        "evaluate_knowledge_candidates",
        accept,
    )

    monkeypatch.setattr(
        pipeline,
        "stage_knowledge_candidates",
        lambda candidates: tuple(
            candidate.candidate_id
            for candidate in candidates
        ),
    )

    pipeline.process(
        source_type="web",
        source_url="https://example.test/nexora",
        raw={
            "source_url": "https://example.test/nexora",
            "title": "Normalized Source",
            "content": "Raw source content.",
        },
        force=True,
    )

    assert captured["source_type"] == "web"
    assert captured["source_url"] == "https://example.test/nexora"

    # This must come from NormalizedContent.full_text, not the raw dict.
    assert (
        "iterative tool execution loop"
        in captured["content"]
    )

    assert staged == []


def test_process_does_not_call_promotion(monkeypatch):
    pipeline, _ = make_pipeline(monkeypatch)

    import core.learning.learning_pipeline as module

    source = open(
        module.__file__,
        "r",
        encoding="utf-8",
    ).read()

    # The canonical process path must not acquire promotion authority.
    process_start = source.index("    def process(")

    next_method = source.find(
        "\n    # ---------------------------------------------------------",
        process_start + 1,
    )

    process_source = source[
        process_start:
        next_method if next_method != -1 else len(source)
    ]

    assert "approve_learning(" not in process_source
    assert "SelfModifier(" not in process_source
    assert "EvolutionEngine(" not in process_source
