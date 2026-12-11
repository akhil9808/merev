import pytest

from core.learning.learning_artifacts import (
    ExperienceRecord,
    LearningArtifact,
    MemoryUseRecord,
    OutcomeRecord,
)


def test_outcome_record_normalizes_and_clamps_scores():
    outcome = OutcomeRecord(
        outcome_id="out-1",
        status="success",
        goal_satisfied=True,
        quality_score=1.5,
        confidence_score=-1.0,
        evidence_ids=["e1", "e2"],
    )

    assert outcome.quality_score == 1.0
    assert outcome.confidence_score == 0.0
    assert outcome.evidence_ids == ("e1", "e2")


def test_experience_requires_identity():
    with pytest.raises(ValueError):
        ExperienceRecord(
            experience_id="",
            task_id="task-1",
            goal="test",
        )

    with pytest.raises(ValueError):
        ExperienceRecord(
            experience_id="exp-1",
            task_id="",
            goal="test",
        )


def test_experience_is_immutable():
    experience = ExperienceRecord(
        experience_id="exp-1",
        task_id="task-1",
        goal="solve problem",
        actions=["inspect", "fix"],
        tools=["tool-a"],
    )

    assert experience.actions == (
        "inspect",
        "fix",
    )

    with pytest.raises(Exception):
        experience.goal = "changed"


def test_learning_artifact_requires_principle():
    with pytest.raises(ValueError):
        LearningArtifact(
            artifact_id="artifact-1",
            artifact_type="strategy",
            principle="",
        )


def test_learning_artifact_keeps_confidence_and_utility_separate():
    artifact = LearningArtifact(
        artifact_id="strategy-1",
        artifact_type="strategy",
        principle="Use strategy A when condition X holds.",
        confidence=0.9,
        utility=0.2,
    )

    assert artifact.confidence == 0.9
    assert artifact.utility == 0.2


def test_learning_artifact_rejects_invalid_counter_totals():
    with pytest.raises(ValueError):
        LearningArtifact(
            artifact_id="strategy-1",
            artifact_type="strategy",
            principle="Use strategy A.",
            application_count=2,
            success_count=2,
            failure_count=2,
        )


def test_learning_artifact_success_rate():
    artifact = LearningArtifact(
        artifact_id="strategy-1",
        artifact_type="strategy",
        principle="Use strategy A.",
        application_count=10,
        success_count=8,
        failure_count=2,
    )

    assert artifact.empirical_success_rate == 0.8


def test_learning_artifact_has_no_success_rate_without_outcomes():
    artifact = LearningArtifact(
        artifact_id="strategy-1",
        artifact_type="strategy",
        principle="Use strategy A.",
    )

    assert artifact.empirical_success_rate is None


def test_learning_artifact_outcome_returns_new_object():
    artifact = LearningArtifact(
        artifact_id="strategy-1",
        artifact_type="strategy",
        principle="Use strategy A.",
    )

    updated = artifact.with_outcome("success")

    assert artifact.application_count == 0
    assert artifact.success_count == 0

    assert updated.application_count == 1
    assert updated.success_count == 1
    assert updated.failure_count == 0


def test_memory_use_record():
    record = MemoryUseRecord(
        use_id="use-1",
        artifact_id="strategy-1",
        experience_id="exp-1",
        retrieved=True,
        injected=True,
        referenced=True,
        influenced_action=True,
        context_match_score=0.85,
    )

    assert record.retrieved is True
    assert record.influenced_action is True
    assert record.context_match_score == 0.85


def test_memory_use_score_is_clamped():
    record = MemoryUseRecord(
        use_id="use-1",
        artifact_id="strategy-1",
        context_match_score=4.0,
    )

    assert record.context_match_score == 1.0
