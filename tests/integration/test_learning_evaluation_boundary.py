from __future__ import annotations

from core.evaluation.evaluator import (
    CandidateEvaluator,
    EvaluationPolicy,
)
from core.evaluation.evaluation_record import EvaluationResult
from core.learning.knowledge_contract import (
    Evidence,
    KnowledgeCandidate,
)


def make_candidate(
    *,
    candidate_id="kc-eval-001",
    claim=(
        "The retrieval layer ranks stored memories before passing "
        "relevant context to the reasoning layer."
    ),
    source_locator="github:example/repo",
    metadata=None,
):
    evidence = Evidence(
        evidence_id=f"ev-{candidate_id}",
        source_type="github",
        source_locator=source_locator,
        source_url="https://github.com/example/repo",
        content_fingerprint="fingerprint-001",
        acquired_at="2026-09-15T00:00:00+00:00",
        extraction_method="test",
        supporting_content=(
            "The retrieval layer ranks stored memories before passing "
            "relevant context to the reasoning layer."
        ),
        extraction_span=None,
        metadata={},
    )

    return KnowledgeCandidate(
        candidate_id=candidate_id,
        claim=claim,
        subject="memory retrieval",
        evidence=(evidence,),
        source_type="github",
        source_locator=source_locator,
        source_url="https://github.com/example/repo",
        content_fingerprint="fingerprint-001",
        acquired_at="2026-09-15T00:00:00+00:00",
        extraction_method="test",
        extraction_confidence=0.70,
        metadata=metadata or {},
        status="candidate",
    )


def test_supported_candidate_is_accepted():
    evaluator = CandidateEvaluator()

    result = evaluator.evaluate(
        make_candidate()
    )

    assert isinstance(result, EvaluationResult)
    assert result.candidate_id == "kc-eval-001"
    assert result.decision == "accepted"

    assert 0.0 <= result.evaluation_confidence <= 1.0
    assert 0.0 <= result.support_score <= 1.0
    assert 0.0 <= result.evidence_quality_score <= 1.0
    assert 0.0 <= result.contradiction_score <= 1.0
    assert 0.0 <= result.duplicate_score <= 1.0


def test_missing_evidence_is_rejected():
    import pytest

    candidate = make_candidate()

    with pytest.raises(ValueError):
        KnowledgeCandidate(
            candidate_id=candidate.candidate_id,
            claim=candidate.claim,
            subject=candidate.subject,
            evidence=(),
            source_type=candidate.source_type,
            source_locator=candidate.source_locator,
            source_url=candidate.source_url,
            content_fingerprint=candidate.content_fingerprint,
            acquired_at=candidate.acquired_at,
            extraction_method=candidate.extraction_method,
            extraction_confidence=candidate.extraction_confidence,
            metadata=candidate.metadata,
            status=candidate.status,
        )


def test_strong_duplicate_requires_review():
    evaluator = CandidateEvaluator()

    candidate = make_candidate()

    existing = [
        {
            "subject": "memory retrieval",
            "lesson": candidate.claim,
        }
    ]

    result = evaluator.evaluate(
        candidate,
        existing_knowledge=existing,
    )

    assert result.decision == "needs_review"
    assert result.duplicate_score >= 0.85
    assert "strong_duplicate_signal" in result.reasons


def test_contradiction_signal_is_not_silently_accepted():
    evaluator = CandidateEvaluator()

    candidate = make_candidate(
        metadata={"contradiction_detected": True}
    )

    result = evaluator.evaluate(candidate)

    assert result.contradiction_score == 1.0
    assert result.decision == "rejected"
    assert "contradiction_signal" in result.reasons


def test_evaluation_confidence_is_not_extraction_confidence():
    evaluator = CandidateEvaluator()

    candidate = make_candidate()

    result = evaluator.evaluate(candidate)

    assert candidate.extraction_confidence == 0.70
    assert result.evaluation_confidence != candidate.extraction_confidence


def test_pipeline_evaluation_does_not_approve_candidate():
    from core.learning.learning_pipeline import LearningPipeline

    pipeline = LearningPipeline()

    candidate = make_candidate()

    results = pipeline.evaluate_knowledge_candidates(
        (candidate,)
    )

    assert len(results) == 1
    assert results[0].candidate_id == candidate.candidate_id
    assert results[0].decision == "needs_review"

    # Evaluation does not mutate candidate approval state.
    assert candidate.status == "candidate"


def test_pipeline_rejects_only_rejected_candidates_from_staging(
    monkeypatch,
):
    from core.learning.learning_pipeline import LearningPipeline

    pipeline = LearningPipeline()

    accepted = make_candidate(
        candidate_id="kc-accepted"
    )

    rejected = make_candidate(
        candidate_id="kc-rejected",
        metadata={"contradiction_detected": True},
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
        "stage_knowledge_candidates",
        fake_stage,
    )

    evaluations, staged_ids = (
        pipeline.evaluate_and_stage_knowledge_candidates(
            (accepted, rejected)
        )
    )

    assert len(evaluations) == 2

    assert evaluations[0].decision == "needs_review"
    assert evaluations[1].decision == "rejected"

    assert staged_ids == ("kc-accepted",)
    assert [c.candidate_id for c in staged] == [
        "kc-accepted"
    ]


def test_evaluator_has_no_promotion_dependency():
    import core.evaluation.evaluator as evaluator_module

    source = open(
        evaluator_module.__file__,
        "r",
        encoding="utf-8",
    ).read()

    assert "SelfModifier(" not in source
    assert "EvolutionEngine(" not in source
    assert "approve_learning(" not in source
    assert ".promote(" not in source
