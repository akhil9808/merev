from tempfile import mkdtemp
from pathlib import Path

from core.learning.learning_artifacts import (
    ExperienceRecord,
    OutcomeRecord,
)
from core.learning.experience_learner import ExperienceLearner
from core.learning.experience_evaluator import ExperienceArtifactEvaluator
from core.learning.experience_lesson_adapter import ExperienceLessonAdapter
from core.memory_hub import MemoryHub


def make_experience(
    experience_id,
    *,
    success=True,
    failure_reason=None,
):
    outcome = OutcomeRecord(
        outcome_id=f"outcome-{experience_id}",
        status="success" if success else "failure",
        goal_satisfied=success,
        summary=(
            "Task completed successfully."
            if success
            else "Task failed."
        ),
        failure_reason=failure_reason,
        evidence_ids=[f"evidence-{experience_id}"],
        quality_score=0.90 if success else 0.40,
        confidence_score=0.90 if success else 0.60,
    )

    return ExperienceRecord(
        experience_id=experience_id,
        task_id=f"task-{experience_id}",
        goal="Complete the research task",
        context={
            "task_class": "research_task",
            "conditions": ["web_available"],
        },
        state={
            "phase": "execution",
        },
        actions=[
            "retrieve_context",
            "analyze_information",
            "produce_answer",
        ],
        tools=[
            "web_search",
        ],
        retrieved_memory_ids=[
            f"memory-{experience_id}",
        ],
        selected_artifact_ids=[],
        outcome=outcome,
        observations=[
            "Retrieved relevant context.",
            "Completed analysis.",
        ],
        execution_trace_ids=[
            f"trace-{experience_id}",
        ],
        environment_fingerprint={
            "platform": "test",
        },
    )


def make_pipeline_result():
    experiences = [
        make_experience("exp-001", success=True),
        make_experience("exp-002", success=True),
        make_experience("exp-003", success=True),
        make_experience(
            "exp-004",
            success=False,
            failure_reason="Insufficient source coverage.",
        ),
    ]

    learner = ExperienceLearner()

    artifact = learner.build_candidate(
        experiences,
        artifact_id="artifact-staging-001",
    )

    assert artifact is not None

    evaluator = ExperienceArtifactEvaluator()

    # IMPORTANT:
    # The canonical evaluator contract evaluates the artifact itself.
    evaluation = evaluator.evaluate(artifact)

    assert evaluation.decision == "accepted"

    adapter = ExperienceLessonAdapter()

    candidate = adapter.to_experience_lesson(
        artifact,
        evaluation,
    )

    assert candidate is not None
    assert candidate["type"] == "experience_lesson"
    assert candidate["candidate_id"] == "artifact-staging-001"
    assert candidate["evaluation_decision"] == "accepted"

    return artifact, evaluation, candidate


_TEST_STORAGE = mkdtemp(prefix="nexora_memoryhub_integration_")
_TEST_ROOT = Path(_TEST_STORAGE)
_TEST_HUB = MemoryHub(
    storage_root=str(_TEST_ROOT),
)


def make_hub():
    # MemoryHub is a process-wide singleton. Reuse the canonical
    # isolated instance rather than constructing a new root per test.
    #
    # Each test gets a clean pending-learning boundary.
    _TEST_HUB.pending_learning = []
    _TEST_HUB._save_pending_learning()

    return _TEST_HUB


def test_real_memoryhub_stages_experience_lesson():
    artifact, evaluation, candidate = make_pipeline_result()

    hub = make_hub()

    result = hub.stage_learning(candidate)

    assert result is True
    assert len(hub.pending_learning) == 1

    staged = hub.pending_learning[0]

    assert staged["candidate_id"] == artifact.artifact_id
    assert staged["type"] == "experience_lesson"
    assert staged["status"] == "pending_review"
    assert staged["evaluation_decision"] == "accepted"

    assert staged["confidence_score"] == candidate[
        "confidence_score"
    ]

    assert staged["supporting_experience_ids"] == (
        candidate["supporting_experience_ids"]
    )

    assert staged["learning_artifact"]["artifact_id"] == (
        artifact.artifact_id
    )


def test_staging_does_not_auto_approve():
    _, _, candidate = make_pipeline_result()

    hub = make_hub()

    assert hub.stage_learning(candidate) is True

    staged = hub.pending_learning[0]

    assert staged["status"] == "pending_review"
    assert hub.get_approved_experience_lessons() == []


def test_evaluation_metadata_survives_staging():
    _, evaluation, candidate = make_pipeline_result()

    hub = make_hub()

    assert hub.stage_learning(candidate) is True

    staged = hub.pending_learning[0]

    assert staged["evaluation_decision"] == (
        evaluation.decision
    )

    assert staged["evaluation_confidence"] == (
        evaluation.evaluation_confidence
    )

    assert staged["evaluation_reasons"] == (
        evaluation.reasons
    )

    assert staged["evaluation_scores"] == {
        "evidence_score": evaluation.evidence_score,
        "consistency_score": evaluation.consistency_score,
        "utility_score": evaluation.utility_score,
        "applicability_score": evaluation.applicability_score,
    }

    assert staged["evaluation_metadata"] == (
        evaluation.metadata
    )


def test_rich_learning_artifact_metadata_survives_staging():
    artifact, _, candidate = make_pipeline_result()

    hub = make_hub()

    assert hub.stage_learning(candidate) is True

    staged = hub.pending_learning[0]
    stored_artifact = staged["learning_artifact"]

    assert stored_artifact["artifact_id"] == (
        artifact.artifact_id
    )
    assert stored_artifact["artifact_type"] == (
        artifact.artifact_type
    )
    assert stored_artifact["strategy"] == (
        artifact.strategy
    )
    assert stored_artifact["task_class"] == (
        artifact.task_class
    )
    assert stored_artifact["conditions"] == list(
        artifact.conditions
    )
    assert stored_artifact["applicability"] == list(
        artifact.applicability
    )
    assert stored_artifact["expected_outcome"] == (
        artifact.expected_outcome
    )
    assert stored_artifact["source_experience_ids"] == list(
        artifact.source_experience_ids
    )
    assert stored_artifact["evidence_ids"] == list(
        artifact.evidence_ids
    )
    assert stored_artifact["utility"] == (
        artifact.utility
    )


def test_staging_is_persisted_only_inside_temporary_storage():
    _, _, candidate = make_pipeline_result()

    root = _TEST_ROOT

    hub = make_hub()

    assert hub.stage_learning(candidate) is True

    pending_file = root / "pending_learning.json"

    assert pending_file.exists()

    real_pending_file = (
        Path("data") / "pending_learning.json"
    )

    assert (
        not real_pending_file.exists()
        or real_pending_file.resolve()
        != pending_file.resolve()
    )


def test_targeted_approval_remains_explicit():
    _, _, candidate = make_pipeline_result()

    hub = make_hub()

    assert hub.stage_learning(candidate) is True

    assert hub.pending_learning[0]["status"] == (
        "pending_review"
    )

    approved = hub.approve_learning_candidates(
        [candidate["candidate_id"]],
        min_confidence=70,
    )

    assert len(approved) == 1
    assert approved[0]["status"] == "approved"

    assert hub.get_approved_experience_lessons()

