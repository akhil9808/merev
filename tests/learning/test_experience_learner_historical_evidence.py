from core.learning.experience_learner import ExperienceLearner
from core.learning.learning_artifacts import ExperienceRecord, OutcomeRecord


def make_experience(index, status):
    outcome = OutcomeRecord(
        outcome_id=f"outcome-{index}",
        status=status,
        goal_satisfied=(status == "success"),
        summary=f"Outcome {index}",
        evidence_ids=(f"evidence-{index}",),
        quality_score=0.9 if status == "success" else 0.4,
        confidence_score=0.9,
    )

    return ExperienceRecord(
        experience_id=f"experience-{index}",
        task_id=f"task-{index}",
        goal="Process privacy request",
        context={
            "task_class": "privacy_request",
            "conditions": ("standard_request",),
        },
        state={"phase": "ready"},
        actions=(
            "validate_request",
            "process_request",
            "close_request",
        ),
        tools=("privacy_tool",),
        retrieved_memory_ids=(),
        selected_artifact_ids=(),
        outcome=outcome,
        observations=("workflow completed",),
        execution_trace_ids=(f"trace-{index}",),
        environment_fingerprint="test-environment",
    )


def build_artifact():
    experiences = (
        make_experience(1, "success"),
        make_experience(2, "success"),
        make_experience(3, "success"),
        make_experience(4, "failure"),
    )

    artifact = ExperienceLearner().build_candidate(
        experiences,
        artifact_id="historical-builder-artifact",
    )

    assert artifact is not None
    return artifact


def test_experience_learner_populates_historical_counts():
    artifact = build_artifact()

    assert artifact.historical_sample_count == 4
    assert artifact.historical_success_count == 3
    assert artifact.historical_failure_count == 1


def test_experience_learner_keeps_application_counters_separate():
    artifact = build_artifact()

    assert artifact.application_count == 0
    assert artifact.success_count == 0
    assert artifact.failure_count == 0


def test_experience_learner_historical_rate_matches_source_outcomes():
    artifact = build_artifact()

    assert artifact.historical_success_rate == 0.75


def test_experience_learner_does_not_derive_historical_counts_from_metadata():
    artifact = build_artifact()

    assert artifact.metadata["successful_experiences"] == 3
    assert artifact.metadata["failed_experiences"] == 1

    assert artifact.historical_success_count == 3
    assert artifact.historical_failure_count == 1
    assert artifact.historical_sample_count == 4
