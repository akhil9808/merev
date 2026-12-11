from core.evaluation import EvaluationRecord, EvaluationResult
from core.learning.knowledge_contract import (
    Evidence,
    KnowledgeCandidate,
)


def test_evidence_requires_source_grounding():
    evidence = Evidence(
        evidence_id="ev-001",
        source_type="web",
        source_locator="https://example.com/article",
        source_url="https://example.com/article",
        content_fingerprint="sha256:test",
        extraction_method="test",
        supporting_content="The source explicitly states the test claim.",
    )

    assert evidence.evidence_id == "ev-001"
    assert evidence.source_type == "web"
    assert evidence.supporting_content


def test_candidate_requires_evidence():
    evidence = Evidence(
        evidence_id="ev-001",
        source_type="web",
        source_locator="https://example.com/article",
        supporting_content="Supported claim.",
    )

    candidate = KnowledgeCandidate.create(
        claim="The system uses evidence-backed learning.",
        subject="learning architecture",
        evidence=[evidence],
        source_type="web",
        source_locator="https://example.com/article",
        source_url="https://example.com/article",
        content_fingerprint="sha256:test",
        extraction_method="test",
        extraction_confidence=0.85,
    )

    assert candidate.candidate_id.startswith("kc-")
    assert candidate.evidence_ids == ("ev-001",)
    assert candidate.to_dict()["evidence_ids"] == ["ev-001"]


def test_candidate_rejects_missing_evidence():
    try:
        KnowledgeCandidate.create(
            claim="Unsupported claim.",
            subject="test",
            evidence=[],
            source_type="web",
            source_locator="https://example.com",
        )
    except ValueError as exc:
        assert "evidence" in str(exc).lower()
    else:
        raise AssertionError(
            "Candidate without evidence must be rejected."
        )


def test_candidate_rejects_invalid_extraction_confidence():
    evidence = Evidence(
        evidence_id="ev-001",
        source_type="web",
        source_locator="https://example.com",
        supporting_content="Claim.",
    )

    try:
        KnowledgeCandidate.create(
            claim="Claim.",
            subject="test",
            evidence=[evidence],
            source_type="web",
            source_locator="https://example.com",
            extraction_confidence=1.5,
        )
    except ValueError as exc:
        assert "extraction_confidence" in str(exc)
    else:
        raise AssertionError(
            "Invalid extraction confidence must be rejected."
        )


def test_evaluation_separates_evaluation_confidence():
    result = EvaluationResult(
        candidate_id="kc-001",
        decision="accepted",
        evaluation_confidence=0.91,
        support_score=0.95,
        evidence_quality_score=0.90,
        contradiction_score=0.05,
        duplicate_score=0.02,
        reasons=("Direct source support.",),
        evaluator="wave1-test",
    )

    assert result.accepted is True
    assert result.requires_review is False
    assert result.evaluation_confidence == 0.91


def test_evaluation_rejects_invalid_decision():
    try:
        EvaluationRecord(
            candidate_id="kc-001",
            decision="promoted",
            evaluation_confidence=0.9,
            support_score=0.9,
            evidence_quality_score=0.9,
            contradiction_score=0.1,
            duplicate_score=0.1,
        )
    except ValueError as exc:
        assert "decision" in str(exc).lower()
    else:
        raise AssertionError(
            "Invalid evaluation decision must be rejected."
        )
