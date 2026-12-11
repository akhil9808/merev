from __future__ import annotations

import pytest

from core.learning.learning_artifacts import (
    ExperienceRecord,
    LearningArtifact,
    OutcomeRecord,
)
from core.learning.memory_use_tracker import MemoryUseTracker


def make_experience(
    *,
    experience_id: str,
    artifact_id: str,
    status: str,
) -> ExperienceRecord:
    return ExperienceRecord(
        experience_id=experience_id,
        task_id=f"task-{experience_id}",
        goal="perform task",
        context={"task_class": "demo"},
        actions=("inspect", "execute"),
        selected_artifact_ids=(artifact_id,),
        outcome=OutcomeRecord(
            outcome_id=f"outcome-{experience_id}",
            status=status,
            goal_satisfied=status == "success",
            summary=status,
            quality_score=1.0 if status == "success" else 0.0,
        ),
    )


def make_artifact() -> LearningArtifact:
    return LearningArtifact(
        artifact_id="artifact-1",
        artifact_type="strategy",
        principle="Use the established sequence.",
        strategy="inspect then execute",
        task_class="demo",
        conditions=("demo condition",),
        applicability=("demo",),
        expected_outcome="task succeeds",
        source_experience_ids=("exp-1", "exp-2"),
        evidence_ids=("evidence-1",),
        historical_sample_count=2,
        historical_success_count=2,
        historical_failure_count=0,
        confidence=0.9,
        utility=1.0,
    )


def test_record_use_creates_canonical_memory_use_record():
    tracker = MemoryUseTracker()

    record = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        experience_id="exp-1",
        retrieved=True,
        injected=True,
        referenced=True,
        influenced_action=True,
        context_match_score=0.95,
    )

    assert record.use_id == "use-1"
    assert record.artifact_id == "artifact-1"
    assert record.experience_id == "exp-1"
    assert record.retrieved is True
    assert record.injected is True
    assert record.referenced is True
    assert record.influenced_action is True
    assert record.context_match_score == 0.95


def test_attach_experience_fills_missing_experience_id():
    tracker = MemoryUseTracker()

    record = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        retrieved=True,
    )

    experience = make_experience(
        experience_id="exp-1",
        artifact_id="artifact-1",
        status="success",
    )

    attached = tracker.attach_experience(record, experience)

    assert attached.experience_id == "exp-1"
    assert attached.artifact_id == "artifact-1"
    assert attached.retrieved is True


def test_attach_rejects_unrelated_artifact():
    tracker = MemoryUseTracker()

    record = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-other",
    )

    experience = make_experience(
        experience_id="exp-1",
        artifact_id="artifact-1",
        status="success",
    )

    with pytest.raises(ValueError, match="selected_artifact_ids"):
        tracker.attach_experience(record, experience)


def test_apply_success_updates_application_evidence_only():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    use = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        experience_id="exp-3",
        referenced=True,
    )

    outcome = OutcomeRecord(
        outcome_id="outcome-3",
        status="success",
        goal_satisfied=True,
        summary="success",
    )

    updated = tracker.apply_outcome(
        artifact=artifact,
        memory_use=use,
        outcome=outcome,
    )

    assert updated.historical_sample_count == 2
    assert updated.historical_success_count == 2
    assert updated.historical_failure_count == 0
    assert updated.application_count == 1
    assert updated.success_count == 1
    assert updated.failure_count == 0


def test_apply_failure_updates_failure_evidence_only():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    use = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        experience_id="exp-3",
    )

    outcome = OutcomeRecord(
        outcome_id="outcome-3",
        status="failure",
        goal_satisfied=False,
        summary="failure",
        failure_reason="execution failed",
    )

    updated = tracker.apply_outcome(
        artifact=artifact,
        memory_use=use,
        outcome=outcome,
    )

    assert updated.historical_sample_count == 2
    assert updated.historical_success_count == 2
    assert updated.historical_failure_count == 0
    assert updated.application_count == 1
    assert updated.success_count == 0
    assert updated.failure_count == 1


def test_apply_requires_matching_artifact():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    use = tracker.record_use(
        use_id="use-1",
        artifact_id="different-artifact",
        experience_id="exp-1",
    )

    outcome = OutcomeRecord(
        outcome_id="outcome-1",
        status="success",
        goal_satisfied=True,
    )

    with pytest.raises(ValueError, match="artifact_id"):
        tracker.apply_outcome(
            artifact=artifact,
            memory_use=use,
            outcome=outcome,
        )


def test_apply_requires_experience_correlation():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    use = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
    )

    outcome = OutcomeRecord(
        outcome_id="outcome-1",
        status="success",
        goal_satisfied=True,
    )

    with pytest.raises(ValueError, match="associated with an experience"):
        tracker.apply_outcome(
            artifact=artifact,
            memory_use=use,
            outcome=outcome,
        )


def test_apply_experience_outcome_requires_matching_experience():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    use = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        experience_id="exp-wrong",
    )

    experience = make_experience(
        experience_id="exp-1",
        artifact_id="artifact-1",
        status="success",
    )

    with pytest.raises(ValueError, match="experience_id"):
        tracker.apply_experience_outcome(
            artifact=artifact,
            memory_use=use,
            experience=experience,
        )


def test_apply_experience_outcome_uses_canonical_experience_outcome():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    experience = make_experience(
        experience_id="exp-3",
        artifact_id="artifact-1",
        status="success",
    )

    use = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        experience_id="exp-3",
        influenced_action=True,
    )

    updated = tracker.apply_experience_outcome(
        artifact=artifact,
        memory_use=use,
        experience=experience,
    )

    assert updated.application_count == 1
    assert updated.success_count == 1
    assert updated.failure_count == 0


def test_apply_outcomes_processes_only_matching_uses():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    matching_use = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        experience_id="exp-3",
    )

    unrelated_use = tracker.record_use(
        use_id="use-2",
        artifact_id="other-artifact",
        experience_id="exp-4",
    )

    experiences = [
        make_experience(
            experience_id="exp-3",
            artifact_id="artifact-1",
            status="success",
        ),
        make_experience(
            experience_id="exp-4",
            artifact_id="other-artifact",
            status="failure",
        ),
    ]

    updated = tracker.apply_outcomes(
        artifact=artifact,
        uses=[matching_use, unrelated_use],
        experiences=experiences,
    )

    assert updated.application_count == 1
    assert updated.success_count == 1
    assert updated.failure_count == 0


def test_historical_evidence_never_becomes_application_evidence():
    tracker = MemoryUseTracker()
    artifact = make_artifact()

    experience = make_experience(
        experience_id="exp-3",
        artifact_id="artifact-1",
        status="success",
    )

    use = tracker.record_use(
        use_id="use-1",
        artifact_id="artifact-1",
        experience_id="exp-3",
    )

    updated = tracker.apply_experience_outcome(
        artifact=artifact,
        memory_use=use,
        experience=experience,
    )

    assert updated.historical_sample_count == 2
    assert updated.historical_success_count == 2
    assert updated.historical_failure_count == 0
    assert updated.application_count == 1
    assert updated.success_count == 1
    assert updated.failure_count == 0
