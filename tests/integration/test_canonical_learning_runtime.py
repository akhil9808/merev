from __future__ import annotations

from dataclasses import dataclass

from core.learning.knowledge_contract import (
    Evidence,
    KnowledgeCandidate,
)
from core.learning.learning_pipeline import LearningPipeline
from core.learning.semantic_extractor import SemanticKnowledgeExtractor


@dataclass
class FakeNormalizedContent:
    source_type: str
    source_url: str
    title: str
    full_text: str
    metadata: dict


def test_canonical_pipeline_can_reach_semantic_extraction():
    """
    Proves the new semantic boundary is reachable from LearningPipeline.

    Network and external LLM calls are intentionally replaced with deterministic
    test doubles. This tests architecture/wiring rather than provider health.
    """

    calls = []

    def fake_llm(prompt: str) -> str:
        calls.append(prompt)

        return (
            "CLAIM: An iterative tool execution loop feeds tool results "
            "into the next execution step.\n"
            "SUBJECT: tool execution"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    pipeline = LearningPipeline()

    # Prove the canonical LearningPipeline exposes the new seam.
    assert hasattr(pipeline, "extract_knowledge_candidates")

    # Inject the deterministic semantic extractor at the boundary by replacing
    # the method's module-level constructor for this controlled runtime test.
    import core.learning.semantic_extractor as semantic_module

    original_class = semantic_module.SemanticKnowledgeExtractor
    semantic_module.SemanticKnowledgeExtractor = lambda: extractor

    try:
        candidates = pipeline.extract_knowledge_candidates(
            source_type="web",
            source_locator="https://example.test/nexora-learning",
            source_url="https://example.test/nexora-learning",
            title="Nexora Learning Runtime",
            content=(
                "The source describes a tool execution loop in which the "
                "result of one tool invocation becomes input to the next "
                "execution step."
            ),
            metadata={"test": True},
        )
    finally:
        semantic_module.SemanticKnowledgeExtractor = original_class

    assert len(candidates) == 1
    assert len(calls) == 1

    candidate = candidates[0]

    assert isinstance(candidate, KnowledgeCandidate)
    assert candidate.claim
    assert candidate.subject == "tool execution"

    assert len(candidate.evidence) == 1

    evidence = candidate.evidence[0]

    assert isinstance(evidence, Evidence)
    assert evidence.source_type == "web"
    assert evidence.source_locator == "https://example.test/nexora-learning"
    assert evidence.source_url == "https://example.test/nexora-learning"
    assert evidence.supporting_content
    assert evidence.content_fingerprint == candidate.content_fingerprint

    assert candidate.evidence_ids == (evidence.evidence_id,)

    # Extraction confidence is not approval/evaluation.
    assert candidate.extraction_confidence == 0.70
    assert candidate.status == "candidate"


def test_candidate_staging_uses_memoryhub_boundary(monkeypatch):
    """
    Proves candidates are converted into the canonical MemoryHub staging
    representation and remain pending_review rather than being promoted.
    """

    staged = []

    class FakeMemoryHub:
        def __init__(self, *args, **kwargs):
            pass
        def stage_learning(self, item):
            staged.append(item)

    monkeypatch.setattr(
        "core.memory_hub.MemoryHub",
        FakeMemoryHub,
    )

    pipeline = LearningPipeline()

    candidate = KnowledgeCandidate(
        candidate_id="kc-runtime-stage-001",
        claim=(
            "A retrieval pipeline can rank stored memories before "
            "passing context to reasoning."
        ),
        subject="memory retrieval",
        evidence=(
            Evidence(
                evidence_id="ev-runtime-stage-001",
                source_type="github",
                source_locator="github:example/nexora",
                source_url="https://github.com/example/nexora",
                content_fingerprint="abc123",
                acquired_at="2026-09-15T00:00:00+00:00",
                extraction_method="test",
                supporting_content=(
                    "The retrieval layer ranks stored memories before "
                    "passing context to reasoning."
                ),
                extraction_span=None,
                metadata={"test": True},
            ),
        ),
        source_type="github",
        source_locator="github:example/nexora",
        source_url="https://github.com/example/nexora",
        content_fingerprint="abc123",
        acquired_at="2026-09-15T00:00:00+00:00",
        extraction_method="test",
        extraction_confidence=0.70,
        metadata={"test": True},
        status="candidate",
    )

    result = pipeline.stage_knowledge_candidates((candidate,))

    assert result == ("kc-runtime-stage-001",)
    assert len(staged) == 1

    item = staged[0]

    assert item["candidate_id"] == candidate.candidate_id
    assert item["lesson"] == candidate.claim
    assert item["claim"] == candidate.claim
    assert item["subject"] == candidate.subject

    assert item["source_type"] == "github"
    assert item["source_locator"] == "github:example/nexora"
    assert item["content_fingerprint"] == "abc123"

    assert item["evidence_ids"] == ["ev-runtime-stage-001"]
    assert len(item["evidence"]) == 1

    assert item["status"] == "pending_review"

    # Staging must never silently approve/publish.
    assert "approved" not in item
    assert item["provenance"]["candidate_id"] == candidate.candidate_id


def test_canonical_runtime_path_preserves_source_to_evidence_identity():
    """
    Deterministic identity proof:
        source locator + content
            -> candidate
            -> evidence
    """

    source_locator = "youtube:runtime-demo-001"
    content = (
        "A scheduler can trigger asynchronous work while keeping the "
        "main execution path independent."
    )

    def fake_llm(_prompt: str) -> str:
        return (
            "CLAIM: A scheduler can trigger asynchronous work while "
            "keeping the main execution path independent.\n"
            "SUBJECT: asynchronous scheduling"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    first = extractor.extract(
        source_type="youtube",
        source_locator=source_locator,
        source_url="https://youtube.com/watch?v=runtime-demo-001",
        title="Runtime Demo",
        content=content,
    )

    second = extractor.extract(
        source_type="youtube",
        source_locator=source_locator,
        source_url="https://youtube.com/watch?v=runtime-demo-001",
        title="Runtime Demo",
        content=content,
    )

    assert len(first) == 1
    assert len(second) == 1

    assert first[0].candidate_id == second[0].candidate_id
    assert first[0].evidence_ids == second[0].evidence_ids
    assert first[0].content_fingerprint == second[0].content_fingerprint
    assert (
        first[0].evidence[0].content_fingerprint
        == second[0].evidence[0].content_fingerprint
    )
