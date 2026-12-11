import pytest

from core.learning.learning_artifacts import (
    ExperienceRecord,
    LearningArtifact,
    OutcomeRecord,
)
from core.learning.experience_evaluator import ExperienceArtifactEvaluator


def make_experience(
    index: int,
    *,
    status: str = "success",
) -> ExperienceRecord:
    return ExperienceRecord(
        experience_id=f"exp-{index}",
        task_id=f"task-{index}",
        goal="process privacy request",
        context={
            "task_class": "privacy_request",
            "conditions": ["standard_request"],
            "applicability": ["standard privacy workflow"],
        },
        state={"status": "ready"},
        actions=(
            "validate_request",
            "process_request",
            "close_request",
        ),
        tools=("privacy_tool",),
        outcome=OutcomeRecord(
            outcome_id=f"outcome-{index}",
            status=status,
            goal_satisfied=status == "success",
            summary="Historical execution result.",
            failure_reason=(
                None
                if status == "success"
                else "historical execution failure"
            ),
            evidence_ids=(f"evidence-{index}",),
            quality_score=0.95,
            confidence_score=0.95,
        ),
        observations=("workflow completed",),
        execution_trace_ids=(f"trace-{index}",),
        environment_fingerprint="test-environment",
    )


def make_artifact(
    *,
    historical_sample_count: int = 4,
    historical_success_count: int = 4,
    historical_failure_count: int = 0,
) -> LearningArtifact:
    return LearningArtifact(
        artifact_id="historical-contract-artifact",
        artifact_type="strategy",
        principle="Reuse the validated privacy workflow.",
        strategy=(
            "validate_request -> "
            "process_request -> "
            "close_request"
        ),
        task_class="privacy_request",
        conditions=("standard_request",),
        applicability=("standard privacy workflow",),
        expected_outcome="Successful privacy request processing.",
        source_experience_ids=(
            "exp-1",
            "exp-2",
            "exp-3",
            "exp-4",
        ),
        evidence_ids=(
            "evidence-1",
            "evidence-2",
            "evidence-3",
            "evidence-4",
        ),
        confidence=0.90,
        utility=(
            historical_success_count / historical_sample_count
            if historical_sample_count
            else 0.0
        ),
        historical_sample_count=historical_sample_count,
        historical_success_count=historical_success_count,
        historical_failure_count=historical_failure_count,
    )


def test_historical_outcomes_are_separate_from_application_counters():
    artifact = make_artifact()

    assert artifact.historical_sample_count == 4
    assert artifact.historical_success_count == 4
    assert artifact.historical_failure_count == 0

    assert artifact.application_count == 0
    assert artifact.success_count == 0
    assert artifact.failure_count == 0


def test_historical_success_rate_does_not_become_empirical_application_rate():
    artifact = make_artifact()

    assert artifact.historical_success_rate == 1.0
    assert artifact.empirical_success_rate is None


def test_historical_mixed_outcomes_are_preserved():
    artifact = make_artifact(
        historical_sample_count=4,
        historical_success_count=3,
        historical_failure_count=1,
    )

    assert artifact.historical_sample_count == 4
    assert artifact.historical_success_count == 3
    assert artifact.historical_failure_count == 1
    assert artifact.historical_success_rate == 0.75

    assert artifact.application_count == 0
    assert artifact.success_count == 0
    assert artifact.failure_count == 0


def test_historical_counts_must_match_sample_count():
    with pytest.raises(ValueError):
        make_artifact(
            historical_sample_count=4,
            historical_success_count=4,
            historical_failure_count=1,
        )


def test_historical_counts_cannot_be_negative():
    with pytest.raises(ValueError):
        make_artifact(
            historical_sample_count=4,
            historical_success_count=-1,
            historical_failure_count=5,
        )


def test_actual_application_remains_separate_from_historical_evidence():
    artifact = make_artifact()

    applied = artifact.with_outcome("success")

    assert applied.historical_sample_count == 4
    assert applied.historical_success_count == 4
    assert applied.historical_failure_count == 0

    assert applied.application_count == 1
    assert applied.success_count == 1
    assert applied.failure_count == 0

    assert applied.historical_success_rate == 1.0
    assert applied.empirical_success_rate == 1.0


def test_evaluator_can_use_historical_consistency_before_first_application():
    artifact = make_artifact()

    result = ExperienceArtifactEvaluator().evaluate(artifact)

    assert result.consistency_score > 0.0
    assert result.reasons == (
        "artifact_meets_current_experience_evaluation_policy",
    )
    assert result.decision == "accepted"


def test_metadata_alone_does_not_create_historical_consistency():
    artifact = LearningArtifact(
        artifact_id="metadata-only-artifact",
        artifact_type="strategy",
        principle="A metadata-only strategy.",
        strategy="do_the_thing",
        task_class="test_task",
        conditions=("test_condition",),
        applicability=("test_applicability",),
        source_experience_ids=(
            "exp-1",
            "exp-2",
            "exp-3",
        ),
        evidence_ids=(
            "evidence-1",
            "evidence-2",
            "evidence-3",
        ),
        confidence=0.90,
        utility=1.0,
        metadata={
            "successful_experiences": 3,
            "failed_experiences": 0,
            "evidence_occurrences": 3,
        },
    )

    result = ExperienceArtifactEvaluator().evaluate(artifact)

    assert result.consistency_score == 0.0
    assert result.decision == "needs_review"
    assert result.reasons == (
        "insufficient_outcome_consistency_evidence",
    )
