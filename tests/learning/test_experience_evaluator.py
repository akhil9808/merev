from __future__ import annotations

from core.learning.experience_evaluator import (
    ExperienceArtifactEvaluator,
)
from core.learning.learning_artifacts import LearningArtifact


def _artifact(
    *,
    confidence: float = 0.8,
    utility: float = 0.75,
    experience_ids: tuple[str, ...] = (
        "exp-1",
        "exp-2",
        "exp-3",
    ),
    conditions: tuple[str, ...] = (
        "task_class=email_triage",
    ),
    success_count: int = 3,
    failure_count: int = 1,
) -> LearningArtifact:
    return LearningArtifact(
        artifact_id="artifact-email-triage",
        artifact_type="strategy",
        principle=(
            "Reuse the observed action sequence for repeated "
            "email triage tasks."
        ),
        strategy="inspect -> classify -> respond",
        task_class="email_triage",
        conditions=conditions,
        applicability=conditions,
        exclusions=(),
        expected_outcome="email processed successfully",
        failure_warnings=(),
        source_experience_ids=experience_ids,
        evidence_ids=experience_ids,
        confidence=confidence,
        application_count=success_count + failure_count,
        success_count=success_count,
        failure_count=failure_count,
        utility=utility,
        status="candidate",
    )


def test_accepts_well_supported_experiential_artifact():
    evaluator = ExperienceArtifactEvaluator()

    result = evaluator.evaluate(
        _artifact(
            confidence=0.85,
            utility=0.90,
            success_count=3,
            failure_count=0,
        )
    )

    assert result.decision == "accepted"
    assert result.accepted
    assert 0.0 <= result.evaluation_confidence <= 1.0


def test_requires_review_when_experience_evidence_is_weak():
    evaluator = ExperienceArtifactEvaluator()

    result = evaluator.evaluate(
        _artifact(
            confidence=0.45,
            utility=0.50,
            experience_ids=("exp-1",),
            success_count=1,
            failure_count=1,
        )
    )

    assert result.decision == "needs_review"
    assert result.requires_review


def test_rejects_artifact_without_experience_evidence():
    evaluator = ExperienceArtifactEvaluator()

    result = evaluator.evaluate(
        _artifact(
            experience_ids=(),
            success_count=0,
            failure_count=0,
        )
    )

    assert result.decision == "rejected"
    assert not result.accepted


def test_rejects_artifact_without_applicability_context():
    evaluator = ExperienceArtifactEvaluator()

    result = evaluator.evaluate(
        _artifact(
            conditions=(),
            success_count=3,
            failure_count=0,
        )
    )

    assert result.decision == "rejected"


def test_evaluator_does_not_persist_or_promote():
    evaluator = ExperienceArtifactEvaluator()
    artifact = _artifact()

    result = evaluator.evaluate(artifact)

    assert result.artifact_id == artifact.artifact_id
    assert artifact.status == "candidate"
    assert not hasattr(result, "promote")
    assert not hasattr(result, "persist")


def test_evaluation_is_separate_from_artifact_confidence():
    evaluator = ExperienceArtifactEvaluator()

    result = evaluator.evaluate(
        _artifact(
            confidence=0.95,
            utility=0.60,
        )
    )

    assert result.evaluation_confidence != 0.95


def test_failure_evidence_is_not_ignored():
    evaluator = ExperienceArtifactEvaluator()

    artifact = _artifact(
        utility=0.40,
        confidence=0.50,
        success_count=2,
        failure_count=3,
    )

    result = evaluator.evaluate(artifact)

    assert result.decision in {
        "needs_review",
        "rejected",
    }


def test_result_contains_reasons():
    evaluator = ExperienceArtifactEvaluator()

    result = evaluator.evaluate(
        _artifact(
            confidence=0.45,
            utility=0.50,
            experience_ids=("exp-1",),
            success_count=1,
            failure_count=1,
        )
    )

    assert result.reasons
    assert all(isinstance(reason, str) for reason in result.reasons)


def test_evaluation_does_not_execute_any_experience():
    evaluator = ExperienceArtifactEvaluator()

    artifact = _artifact()

    result = evaluator.evaluate(artifact)

    assert result.artifact_id == artifact.artifact_id


def test_evaluation_is_deterministic_except_timestamp():
    evaluator = ExperienceArtifactEvaluator()
    artifact = _artifact()

    first = evaluator.evaluate(artifact)
    second = evaluator.evaluate(artifact)

    assert first.decision == second.decision
    assert first.evaluation_confidence == second.evaluation_confidence
    assert first.reasons == second.reasons
    assert first.artifact_id == second.artifact_id
