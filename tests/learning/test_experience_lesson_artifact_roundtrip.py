import pytest

from core.learning.experience_evaluator import (
    ExperienceEvaluationResult,
)
from core.learning.experience_lesson_adapter import (
    ExperienceLessonAdapter,
)
from core.learning.learning_artifacts import (
    LearningArtifact,
)


def make_artifact():
    return LearningArtifact(
        artifact_id="artifact-roundtrip-001",
        artifact_type="strategy",
        principle="Reuse the proven research workflow.",
        strategy="retrieve -> verify -> synthesize",
        task_class="research_task",
        conditions=(
            "web_available",
            "standard_research_request",
        ),
        applicability=(
            "research tasks with external sources",
        ),
        exclusions=(
            "offline-only tasks",
        ),
        expected_outcome="higher-quality research result",
        failure_warnings=(
            "do not rely on a single source",
        ),
        source_experience_ids=(
            "exp-001",
            "exp-002",
            "exp-003",
            "exp-004",
        ),
        evidence_ids=(
            "evidence-001",
            "evidence-002",
            "evidence-003",
            "evidence-004",
        ),
        confidence=0.87,
        historical_sample_count=4,
        historical_success_count=3,
        historical_failure_count=1,
        retrieval_count=7,
        application_count=3,
        success_count=2,
        failure_count=1,
        utility=0.73,
        status="approved",
        version=4,
        supersedes_artifact_id="artifact-roundtrip-000",
        metadata={
            "origin": "experience_learning",
            "test_marker": "roundtrip",
        },
    )


def accepted_evaluation(artifact):
    return ExperienceEvaluationResult(
        artifact_id=artifact.artifact_id,
        decision="accepted",
        evaluation_confidence=0.95,
        evidence_score=1.0,
        consistency_score=0.90,
        utility_score=0.85,
        applicability_score=1.0,
        reasons=("roundtrip_test_acceptance",),
        evaluator="test",
    )


def test_learning_artifact_metadata_preserves_complete_state():
    artifact = make_artifact()
    evaluation = accepted_evaluation(artifact)

    candidate = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    stored = candidate["learning_artifact"]

    assert stored["artifact_id"] == artifact.artifact_id
    assert stored["artifact_type"] == artifact.artifact_type
    assert stored["principle"] == artifact.principle
    assert stored["strategy"] == artifact.strategy
    assert stored["task_class"] == artifact.task_class
    assert stored["conditions"] == list(artifact.conditions)
    assert stored["applicability"] == list(artifact.applicability)
    assert stored["exclusions"] == list(artifact.exclusions)
    assert stored["expected_outcome"] == artifact.expected_outcome
    assert stored["failure_warnings"] == list(
        artifact.failure_warnings
    )

    assert stored["source_experience_ids"] == list(
        artifact.source_experience_ids
    )
    assert stored["evidence_ids"] == list(
        artifact.evidence_ids
    )

    assert stored["confidence"] == artifact.confidence
    assert stored["historical_sample_count"] == (
        artifact.historical_sample_count
    )
    assert stored["historical_success_count"] == (
        artifact.historical_success_count
    )
    assert stored["historical_failure_count"] == (
        artifact.historical_failure_count
    )

    assert stored["retrieval_count"] == artifact.retrieval_count
    assert stored["application_count"] == artifact.application_count
    assert stored["success_count"] == artifact.success_count
    assert stored["failure_count"] == artifact.failure_count

    assert stored["utility"] == artifact.utility
    assert stored["status"] == artifact.status
    assert stored["version"] == artifact.version
    assert stored["supersedes_artifact_id"] == (
        artifact.supersedes_artifact_id
    )
    assert stored["metadata"] == artifact.metadata


def test_historical_and_application_counters_are_not_conflated():
    artifact = make_artifact()
    evaluation = accepted_evaluation(artifact)

    candidate = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    stored = candidate["learning_artifact"]

    assert stored["historical_success_count"] == 3
    assert stored["historical_failure_count"] == 1

    assert stored["application_count"] == 3
    assert stored["success_count"] == 2
    assert stored["failure_count"] == 1

    assert (
        stored["historical_success_count"]
        != stored["success_count"]
    )


def test_roundtrip_metadata_is_json_compatible():
    artifact = make_artifact()
    evaluation = accepted_evaluation(artifact)

    candidate = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    import json

    encoded = json.dumps(candidate["learning_artifact"])

    assert encoded
    decoded = json.loads(encoded)

    assert decoded["artifact_id"] == artifact.artifact_id
    assert decoded["utility"] == artifact.utility
    assert decoded["version"] == artifact.version
