from pathlib import Path

import pytest

from core.learning.experience_lesson_adapter import (
    ExperienceLessonAdapter,
)
from core.learning.learning_artifacts import (
    ExperienceRecord,
    LearningArtifact,
    MemoryUseRecord,
    OutcomeRecord,
)
from core.memory.stores.knowledge_store import KnowledgeStore
from core.memory_hub import MemoryHub


def make_artifact(
    *,
    artifact_id="artifact-c5c",
    application_count=0,
    success_count=0,
    failure_count=0,
    utility=1.0,
):
    return LearningArtifact(
        artifact_id=artifact_id,
        artifact_type="strategy",
        principle="Reuse a validated strategy when the task matches.",
        strategy="Apply the previously successful sequence.",
        task_class="research",
        conditions=("same task class",),
        applicability=("repeatable task",),
        exclusions=("different environment",),
        expected_outcome="Improved task completion.",
        failure_warnings=("Do not use when the context differs.",),
        source_experience_ids=("exp-1", "exp-2", "exp-3"),
        evidence_ids=("evidence-1", "evidence-2", "evidence-3"),
        confidence=0.9,
        historical_sample_count=3,
        historical_success_count=3,
        historical_failure_count=0,
        retrieval_count=5,
        application_count=application_count,
        success_count=success_count,
        failure_count=failure_count,
        utility=utility,
        status="approved",
        version=1,
        metadata={"origin": "c5c-test"},
    )


def make_entry(artifact):
    return {
        "type": "experience_lesson",
        "candidate_id": artifact.artifact_id,
        "lesson": "Validated reusable strategy.",
        "subject": "research",
        "supporting_experience_ids": [
            "exp-1",
            "exp-2",
            "exp-3",
        ],
        "success_count": 3,
        "failure_count": 0,
        "sample_size": 3,
        "success_rate": 1.0,
        "confidence": artifact.confidence,
        "confidence_score": int(artifact.confidence * 100),
        "source": "episodic_experience",
        "status": "approved",
        "learning_artifact": (
            ExperienceLessonAdapter()
            ._learning_artifact_metadata(artifact)
        ),
    }


def make_experience(
    *,
    experience_id="experience-c5c",
    selected_artifact_ids=("artifact-c5c",),
    outcome_status="success",
):
    outcome = OutcomeRecord(
        outcome_id=f"outcome-{experience_id}",
        status=outcome_status,
        goal_satisfied=(
            outcome_status == "success"
        ),
        summary=f"Outcome: {outcome_status}",
        failure_reason=(
            None
            if outcome_status == "success"
            else "strategy failed"
        ),
        evidence_ids=(
            f"evidence-{experience_id}",
        ),
        quality_score=0.9,
        confidence_score=0.9,
    )

    return ExperienceRecord(
        experience_id=experience_id,
        task_id=f"task-{experience_id}",
        goal="research task",
        context={"task_class": "research"},
        state={"status": "ready"},
        actions=("inspect", "research", "respond"),
        tools=("research_tool",),
        retrieved_memory_ids=("artifact-c5c",),
        selected_artifact_ids=selected_artifact_ids,
        outcome=outcome,
        observations=("artifact was selected",),
        execution_trace_ids=(
            f"trace-{experience_id}",
        ),
        environment_fingerprint="env-c5c",
    )


def make_store(tmp_path):
    return KnowledgeStore(
        str(Path(tmp_path) / "knowledge.json")
    )


def make_hub(tmp_path):
    hub = MemoryHub.__new__(MemoryHub)

    hub._knowledge = make_store(tmp_path)
    hub._semantic_indexer = None

    return hub


def seed_hub(tmp_path, artifact):
    hub = make_hub(tmp_path)

    assert hub._knowledge.add(
        make_entry(artifact)
    ) is True

    return hub


def make_use(experience_id="experience-c5c"):
    return MemoryUseRecord(
        use_id=(
            f"memory-use:{experience_id}:artifact-c5c"
        ),
        artifact_id="artifact-c5c",
        experience_id=experience_id,
        retrieved=True,
        injected=True,
        referenced=True,
        influenced_action=True,
        context_match_score=0.95,
    )


def get_persisted_artifact(hub):
    entry = next(
        item
        for item in hub._knowledge._entries
        if item.get("candidate_id") == "artifact-c5c"
    )

    return LearningArtifact.from_dict(
        entry["learning_artifact"]
    )


def test_c5c_success_outcome_persists_application_feedback(
    tmp_path,
):
    artifact = make_artifact(
        application_count=1,
        success_count=1,
        failure_count=0,
        utility=1.0,
    )

    experience = make_experience(
        outcome_status="success"
    )

    memory_use = make_use()

    hub = seed_hub(
        tmp_path,
        artifact,
    )

    updated = hub._apply_experience_artifact_outcome(
        artifact=artifact,
        memory_use=memory_use,
        experience=experience,
    )

    assert updated.application_count == 2
    assert updated.success_count == 2
    assert updated.failure_count == 0
    assert updated.utility == pytest.approx(1.0)

    persisted = get_persisted_artifact(hub)

    assert persisted.application_count == 2
    assert persisted.success_count == 2
    assert persisted.failure_count == 0
    assert persisted.utility == pytest.approx(1.0)


def test_c5c_failure_outcome_updates_utility_and_persists(
    tmp_path,
):
    artifact = make_artifact(
        application_count=1,
        success_count=1,
        failure_count=0,
        utility=1.0,
    )

    experience = make_experience(
        outcome_status="failure"
    )

    memory_use = make_use()

    hub = seed_hub(
        tmp_path,
        artifact,
    )

    updated = hub._apply_experience_artifact_outcome(
        artifact=artifact,
        memory_use=memory_use,
        experience=experience,
    )

    assert updated.application_count == 2
    assert updated.success_count == 1
    assert updated.failure_count == 1
    assert updated.empirical_success_rate == pytest.approx(
        0.5
    )
    assert updated.utility == pytest.approx(0.5)

    persisted = get_persisted_artifact(hub)

    assert persisted.application_count == 2
    assert persisted.success_count == 1
    assert persisted.failure_count == 1
    assert persisted.utility == pytest.approx(0.5)


def test_c5c_multiple_outcomes_produce_empirical_utility(
    tmp_path,
):
    artifact = make_artifact(
        application_count=2,
        success_count=2,
        failure_count=0,
        utility=1.0,
    )

    success_experience = make_experience(
        experience_id="experience-success",
        outcome_status="success",
    )

    success_use = make_use(
        "experience-success"
    )

    hub = seed_hub(
        tmp_path,
        artifact,
    )

    after_success = (
        hub._apply_experience_artifact_outcome(
            artifact=artifact,
            memory_use=success_use,
            experience=success_experience,
        )
    )

    failure_experience = make_experience(
        experience_id="experience-failure",
        outcome_status="failure",
    )

    failure_use = make_use(
        "experience-failure"
    )

    after_failure = (
        hub._apply_experience_artifact_outcome(
            artifact=after_success,
            memory_use=failure_use,
            experience=failure_experience,
        )
    )

    assert after_failure.application_count == 4
    assert after_failure.success_count == 3
    assert after_failure.failure_count == 1
    assert after_failure.empirical_success_rate == pytest.approx(
        0.75
    )
    assert after_failure.utility == pytest.approx(0.75)

    persisted = get_persisted_artifact(hub)

    assert persisted.application_count == 4
    assert persisted.success_count == 3
    assert persisted.failure_count == 1
    assert persisted.utility == pytest.approx(0.75)


def test_c5c_historical_evidence_remains_unchanged(
    tmp_path,
):
    artifact = make_artifact(
        application_count=2,
        success_count=2,
        failure_count=0,
        utility=1.0,
    )

    experience = make_experience(
        outcome_status="failure"
    )

    memory_use = make_use()

    hub = seed_hub(
        tmp_path,
        artifact,
    )

    updated = hub._apply_experience_artifact_outcome(
        artifact=artifact,
        memory_use=memory_use,
        experience=experience,
    )

    assert updated.historical_sample_count == 3
    assert updated.historical_success_count == 3
    assert updated.historical_failure_count == 0

    persisted = get_persisted_artifact(hub)

    assert persisted.historical_sample_count == 3
    assert persisted.historical_success_count == 3
    assert persisted.historical_failure_count == 0


def test_c5c_persistence_survives_store_reload(
    tmp_path,
):
    artifact = make_artifact(
        application_count=1,
        success_count=1,
        failure_count=0,
        utility=1.0,
    )

    experience = make_experience(
        outcome_status="failure"
    )

    memory_use = make_use()

    hub = seed_hub(
        tmp_path,
        artifact,
    )

    hub._apply_experience_artifact_outcome(
        artifact=artifact,
        memory_use=memory_use,
        experience=experience,
    )

    reloaded = KnowledgeStore(
        str(Path(tmp_path) / "knowledge.json")
    )

    entry = next(
        item
        for item in reloaded._entries
        if item.get("candidate_id") == "artifact-c5c"
    )

    persisted = LearningArtifact.from_dict(
        entry["learning_artifact"]
    )

    assert persisted.application_count == 2
    assert persisted.success_count == 1
    assert persisted.failure_count == 1
    assert persisted.utility == pytest.approx(0.5)


def test_c5c_nonselected_artifact_fails_closed():
    artifact = make_artifact()

    experience = make_experience(
        selected_artifact_ids=(),
        outcome_status="success",
    )

    memory_use = make_use()

    from core.learning.memory_use_tracker import (
        MemoryUseTracker,
    )

    tracker = MemoryUseTracker()

    with pytest.raises(ValueError):
        tracker.apply_experience_outcome(
            artifact=artifact,
            memory_use=memory_use,
            experience=experience,
        )


def test_c5c_mismatched_experience_fails_closed():
    artifact = make_artifact()

    experience = make_experience(
        experience_id="experience-right",
        outcome_status="success",
    )

    memory_use = make_use(
        "experience-wrong"
    )

    from core.learning.memory_use_tracker import (
        MemoryUseTracker,
    )

    tracker = MemoryUseTracker()

    with pytest.raises(ValueError):
        tracker.apply_experience_outcome(
            artifact=artifact,
            memory_use=memory_use,
            experience=experience,
        )


def test_c5c_missing_outcome_fails_closed():
    artifact = make_artifact()

    experience = ExperienceRecord(
        experience_id="experience-no-outcome",
        task_id="task-no-outcome",
        goal="research task",
        context={"task_class": "research"},
        state={"status": "ready"},
        actions=("inspect",),
        tools=("research_tool",),
        retrieved_memory_ids=("artifact-c5c",),
        selected_artifact_ids=("artifact-c5c",),
        outcome=None,
        observations=(),
        execution_trace_ids=("trace-no-outcome",),
        environment_fingerprint="env-c5c",
    )

    memory_use = MemoryUseRecord(
        use_id="memory-use:no-outcome:artifact-c5c",
        artifact_id="artifact-c5c",
        experience_id="experience-no-outcome",
        retrieved=True,
        injected=True,
        referenced=True,
        influenced_action=True,
    )

    from core.learning.memory_use_tracker import (
        MemoryUseTracker,
    )

    tracker = MemoryUseTracker()

    with pytest.raises(ValueError):
        tracker.apply_experience_outcome(
            artifact=artifact,
            memory_use=memory_use,
            experience=experience,
        )
