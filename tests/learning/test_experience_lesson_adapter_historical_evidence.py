from core.learning.experience_evaluator import (
    ExperienceEvaluationResult,
)
from core.learning.experience_lesson_adapter import (
    ExperienceLessonAdapter,
)
from core.learning.learning_artifacts import LearningArtifact


def make_artifact():
    return LearningArtifact(
        artifact_id="historical-adapter-contract",
        artifact_type="strategy",
        principle="Reuse the validated workflow.",
        strategy="validate -> process -> close",
        task_class="privacy_request",
        conditions=("standard_request",),
        applicability=("standard privacy workflow",),
        expected_outcome="Successful completion.",
        source_experience_ids=(
            "experience-1",
            "experience-2",
            "experience-3",
            "experience-4",
        ),
        evidence_ids=(
            "outcome-1",
            "outcome-2",
            "outcome-3",
            "outcome-4",
        ),
        confidence=0.9,
        utility=0.75,
        historical_sample_count=4,
        historical_success_count=3,
        historical_failure_count=1,
        application_count=0,
        success_count=0,
        failure_count=0,
    )


def make_evaluation(artifact):
    return ExperienceEvaluationResult(
        artifact_id=artifact.artifact_id,
        decision="accepted",
        evaluation_confidence=0.9,
        evidence_score=1.0,
        consistency_score=0.825,
        utility_score=0.75,
        applicability_score=1.0,
        reasons=(),
        metadata={},
    )


def test_adapter_uses_historical_outcomes_for_initial_lesson():
    artifact = make_artifact()
    evaluation = make_evaluation(artifact)

    candidate = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    assert candidate["sample_size"] == 4
    assert candidate["success_count"] == 3
    assert candidate["failure_count"] == 1
    assert candidate["success_rate"] == 0.75


def test_adapter_does_not_treat_application_counters_as_historical_evidence():
    artifact = make_artifact()

    assert artifact.application_count == 0
    assert artifact.success_count == 0
    assert artifact.failure_count == 0

    assert artifact.historical_sample_count == 4
    assert artifact.historical_success_count == 3
    assert artifact.historical_failure_count == 1
