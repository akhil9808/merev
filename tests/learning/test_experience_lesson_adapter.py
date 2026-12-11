from __future__ import annotations

import pytest

from core.learning.experience_evaluator import (
    ExperienceArtifactEvaluator,
    ExperienceEvaluationResult,
)
from core.learning.learning_artifacts import LearningArtifact


def _artifact(
    *,
    artifact_id: str = "artifact-email-triage",
    experience_ids: tuple[str, ...] = (
        "exp-1",
        "exp-2",
        "exp-3",
    ),
    evidence_ids: tuple[str, ...] = (
        "ev-1",
        "ev-2",
        "ev-3",
    ),
    success_count: int = 3,
    failure_count: int = 0,
) -> LearningArtifact:
    return LearningArtifact(
        artifact_id=artifact_id,
        artifact_type="strategy",
        principle=(
            "Reuse the observed action sequence for repeated "
            "email triage tasks."
        ),
        strategy="inspect -> classify -> respond",
        task_class="email_triage",
        conditions=("task_class=email_triage",),
        applicability=("email triage tasks with standard routing",),
        exclusions=("non-standard escalation cases",),
        expected_outcome="email processed successfully",
        failure_warnings=("avoid automatic response for uncertain cases",),
        source_experience_ids=experience_ids,
        evidence_ids=evidence_ids,
        confidence=0.85,

        # These values describe the historical experiences that
        # produced the learning artifact.
        historical_sample_count=(
            success_count + failure_count
        ),
        historical_success_count=success_count,
        historical_failure_count=failure_count,

        # The artifact has not yet been applied after creation.
        application_count=0,
        success_count=0,
        failure_count=0,

        utility=(
            success_count / (success_count + failure_count)
            if success_count + failure_count
            else 0.0
        ),
        status="candidate",
        version=1,
    )


def _accepted_evaluation(
    artifact: LearningArtifact,
) -> ExperienceEvaluationResult:
    return ExperienceEvaluationResult(
        artifact_id=artifact.artifact_id,
        decision="accepted",
        evaluation_confidence=0.90,
        evidence_score=1.0,
        consistency_score=0.95,
        utility_score=0.90,
        applicability_score=1.0,
        reasons=("artifact_meets_current_experience_evaluation_policy",),
        evaluator="deterministic_experience_artifact_evaluator",
        evaluated_at="2026-10-03T00:00:00+00:00",
        metadata={
            "acceptance_threshold": 0.70,
            "review_threshold": 0.45,
        },
    )


def test_adapter_accepts_evaluated_artifact():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    adapter = ExperienceLessonAdapter()

    lesson = adapter.to_experience_lesson(
        artifact,
        evaluation,
    )

    assert lesson["type"] == "experience_lesson"
    assert lesson["candidate_id"] == artifact.artifact_id
    assert lesson["status"] == "candidate"


def test_preserves_supporting_experience_ids():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    lesson = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    assert lesson["supporting_experience_ids"] == [
        "exp-1",
        "exp-2",
        "exp-3",
    ]


def test_preserves_outcome_statistics():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact(
        success_count=2,
        failure_count=1,
    )
    evaluation = _accepted_evaluation(artifact)

    lesson = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    assert lesson["success_count"] == 2
    assert lesson["failure_count"] == 1
    assert lesson["sample_size"] == 3
    assert lesson["success_rate"] == pytest.approx(2 / 3)


def test_preserves_confidence_and_evaluation_metadata():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    lesson = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    assert lesson["confidence"] == pytest.approx(artifact.confidence)
    assert lesson["confidence_score"] == round(
        artifact.confidence * 100
    )

    assert lesson["evaluation_decision"] == "accepted"
    assert lesson["evaluation_confidence"] == pytest.approx(0.90)
    assert lesson["evaluation_reasons"] == (
        "artifact_meets_current_experience_evaluation_policy",
    )


def test_preserves_richer_learning_artifact_metadata():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    lesson = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    metadata = lesson["learning_artifact"]

    assert metadata["artifact_id"] == artifact.artifact_id
    assert metadata["artifact_type"] == artifact.artifact_type
    assert metadata["principle"] == artifact.principle
    assert metadata["strategy"] == artifact.strategy
    assert metadata["task_class"] == artifact.task_class
    assert metadata["conditions"] == list(artifact.conditions)
    assert metadata["applicability"] == list(artifact.applicability)
    assert metadata["exclusions"] == list(artifact.exclusions)
    assert metadata["expected_outcome"] == artifact.expected_outcome
    assert metadata["failure_warnings"] == list(
        artifact.failure_warnings
    )
    assert metadata["utility"] == pytest.approx(artifact.utility)
    assert metadata["version"] == artifact.version


def test_rejects_non_accepted_evaluation():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = ExperienceEvaluationResult(
        artifact_id=artifact.artifact_id,
        decision="needs_review",
        evaluation_confidence=0.60,
        evidence_score=0.60,
        consistency_score=0.60,
        utility_score=0.60,
        applicability_score=0.60,
        reasons=("requires_review",),
    )

    with pytest.raises(ValueError, match="accepted"):
        ExperienceLessonAdapter().to_experience_lesson(
            artifact,
            evaluation,
        )


def test_rejects_rejected_evaluation():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = ExperienceEvaluationResult(
        artifact_id=artifact.artifact_id,
        decision="rejected",
        evaluation_confidence=0.20,
        evidence_score=0.20,
        consistency_score=0.20,
        utility_score=0.20,
        applicability_score=0.20,
        reasons=("insufficient_evidence",),
    )

    with pytest.raises(ValueError, match="accepted"):
        ExperienceLessonAdapter().to_experience_lesson(
            artifact,
            evaluation,
        )


def test_rejects_artifact_with_fewer_than_three_experiences():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact(
        experience_ids=("exp-1", "exp-2"),
        evidence_ids=("ev-1", "ev-2"),
        success_count=2,
        failure_count=0,
    )

    evaluation = _accepted_evaluation(artifact)

    with pytest.raises(ValueError, match="3"):
        ExperienceLessonAdapter().to_experience_lesson(
            artifact,
            evaluation,
        )


def test_rejects_evaluation_for_different_artifact():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact(artifact_id="artifact-a")
    evaluation = _accepted_evaluation(
        _artifact(artifact_id="artifact-b")
    )

    with pytest.raises(ValueError, match="artifact_id"):
        ExperienceLessonAdapter().to_experience_lesson(
            artifact,
            evaluation,
        )


def test_adapter_does_not_persist_or_approve():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    lesson = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    assert lesson["status"] == "candidate"
    assert "memory_hub" not in lesson
    assert "promote" not in lesson
    assert "approve" not in lesson


def test_adapter_output_is_deterministic():
    from core.learning.experience_lesson_adapter import (
        ExperienceLessonAdapter,
    )

    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    adapter = ExperienceLessonAdapter()

    first = adapter.to_experience_lesson(
        artifact,
        evaluation,
    )
    second = adapter.to_experience_lesson(
        artifact,
        evaluation,
    )

    assert first == second
