from __future__ import annotations

from pathlib import Path

import pytest

from core.learning.knowledge_contract import Evidence, KnowledgeCandidate
from core.learning.semantic_extractor import SemanticKnowledgeExtractor


def test_semantic_extractor_produces_evidence_bound_candidate():
    def fake_llm(_prompt: str) -> str:
        return (
            "CLAIM: The source describes an iterative tool execution loop "
            "where tool results feed the next execution step.\n"
            "SUBJECT: tool execution"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    candidates = extractor.extract(
        source_type="web",
        source_locator="https://example.com/article",
        source_url="https://example.com/article",
        title="Tool execution",
        content=(
            "The system executes a tool, consumes its result, and feeds "
            "that result into the next execution step."
        ),
    )

    assert len(candidates) == 1

    candidate = candidates[0]

    assert isinstance(candidate, KnowledgeCandidate)
    assert candidate.claim
    assert candidate.evidence_ids

    evidence = candidate.evidence[0]

    assert isinstance(evidence, Evidence)
    assert evidence.source_type == "web"
    assert evidence.source_locator == "https://example.com/article"
    assert evidence.supporting_content


def test_extraction_confidence_is_distinct_from_evaluation_confidence():
    def fake_llm(_prompt: str) -> str:
        return (
            "CLAIM: Vector retrieval can provide relevant stored context "
            "for later reasoning.\n"
            "SUBJECT: retrieval"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    candidate = extractor.extract(
        source_type="github",
        source_locator="github:example/repo",
        source_url="https://github.com/example/repo",
        title="Repository",
        content="Vector retrieval provides stored context for later reasoning.",
    )[0]

    assert candidate.extraction_confidence == pytest.approx(0.70)

    # Evaluation is deliberately not embedded in the candidate.
    assert not hasattr(candidate, "evaluation_confidence")
    assert not hasattr(candidate, "support_score")


def test_unsupported_or_low_value_llm_output_is_rejected():
    def fake_llm(_prompt: str) -> str:
        return (
            "CLAIM: This is a robust platform with seamless integration.\n"
            "SUBJECT: architecture"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    candidates = extractor.extract(
        source_type="web",
        source_locator="https://example.com",
        source_url="https://example.com",
        title="Example",
        content="Example source content with actual details.",
    )

    assert candidates == ()


def test_candidate_evidence_has_source_fingerprint():
    def fake_llm(_prompt: str) -> str:
        return (
            "CLAIM: Async execution allows independent work to proceed "
            "without blocking the caller.\n"
            "SUBJECT: asynchronous execution"
        )

    content = "Async execution allows independent work to proceed."

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    candidate = extractor.extract(
        source_type="youtube",
        source_locator="youtube:abc123",
        source_url="https://youtube.com/watch?v=abc123",
        title="Async execution",
        content=content,
    )[0]

    assert candidate.content_fingerprint
    assert candidate.evidence[0].content_fingerprint == candidate.content_fingerprint


def test_extraction_does_not_promote_knowledge():
    def fake_llm(_prompt: str) -> str:
        return (
            "CLAIM: A retrieval pipeline can rank candidate memories "
            "before passing context to reasoning.\n"
            "SUBJECT: memory retrieval"
        )

    extractor = SemanticKnowledgeExtractor(llm_callable=fake_llm)

    candidate = extractor.extract(
        source_type="web",
        source_locator="https://example.com/retrieval",
        source_url="https://example.com/retrieval",
        title="Retrieval",
        content="A retrieval pipeline can rank candidate memories.",
    )[0]

    assert candidate.status == "candidate"
    assert candidate.metadata["adapter"] == "semantic_knowledge_extractor"
