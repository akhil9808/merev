import json
from pathlib import Path
from tempfile import mkdtemp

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
            "search source",
            "validate source",
            "synthesize findings",
        ],
        tools=[
            "web_search",
        ],
        retrieved_memory_ids=[],
        selected_artifact_ids=[],
        outcome=outcome,
        observations=[
            "Source validation completed before synthesis."
            if success
            else "Source validation was insufficient."
        ],
        execution_trace_ids=[
            f"trace-{experience_id}",
        ],
        environment_fingerprint={
            "runtime": "test",
        },
    )


def make_pipeline_result():
    experiences = [
        make_experience("experience-001", success=True),
        make_experience("experience-002", success=True),
        make_experience("experience-003", success=True),
    ]

    learner = ExperienceLearner()

    artifact = learner.build_candidate(
        experiences,
        artifact_id="artifact-retrieval-001",
    )

    assert artifact is not None

    evaluator = ExperienceArtifactEvaluator()

    evaluation = evaluator.evaluate(
        artifact,
    )

    assert evaluation is not None
    assert evaluation.decision == "accepted"

    adapter = ExperienceLessonAdapter()

    candidate = adapter.to_experience_lesson(
        artifact,
        evaluation,
    )

    assert candidate is not None
    assert candidate["type"] == "experience_lesson"
    assert candidate["candidate_id"] == "artifact-retrieval-001"
    assert candidate["evaluation_decision"] == "accepted"

    return artifact, evaluation, candidate


_TEST_STORAGE = mkdtemp(
    prefix="nexora_identity_retrieval_"
)

_TEST_ROOT = Path(_TEST_STORAGE)

_TEST_HUB = MemoryHub(
    storage_root=str(_TEST_ROOT),
)


def make_hub():
    # MemoryHub is a process-wide singleton. Each identity-retrieval
    # test must start with a completely isolated KnowledgeStore state.
    _TEST_HUB.pending_learning = []
    _TEST_HUB._save_pending_learning()

    _TEST_HUB._knowledge._entries = []
    _TEST_HUB._knowledge._hashes = set()
    _TEST_HUB._knowledge._save()

    return _TEST_HUB


def approve_candidate(candidate):
    hub = make_hub()

    result = hub.stage_learning(candidate)

    assert result is True
    assert len(hub.pending_learning) == 1

    approved = hub.approve_learning_candidates(
        [candidate["candidate_id"]],
        min_confidence=70,
    )

    assert len(approved) == 1
    assert approved[0]["status"] == "approved"

    return hub


def test_recall_records_preserves_candidate_identity():
    artifact, _, candidate = make_pipeline_result()

    hub = approve_candidate(candidate)

    records = hub._knowledge.recall_records(
        "research task",
        min_confidence=0.7,
    )

    assert len(records) == 1
    assert records[0]["candidate_id"] == artifact.artifact_id


def test_recall_records_preserves_nested_learning_artifact():
    artifact, _, candidate = make_pipeline_result()

    hub = approve_candidate(candidate)

    records = hub._knowledge.recall_records(
        "research task",
    )

    assert len(records) == 1

    stored_artifact = records[0]["learning_artifact"]

    assert stored_artifact["artifact_id"] == artifact.artifact_id
    assert stored_artifact["artifact_type"] == artifact.artifact_type
    assert stored_artifact["version"] == artifact.version


def test_recall_records_preserves_utility_and_applicability():
    artifact, _, candidate = make_pipeline_result()

    hub = approve_candidate(candidate)

    records = hub._knowledge.recall_records(
        "research task",
    )

    assert len(records) == 1

    stored_artifact = records[0]["learning_artifact"]

    assert stored_artifact["utility"] == artifact.utility

    for item in artifact.applicability:
        assert item in stored_artifact["applicability"]


def test_recall_legacy_contract_remains_json_string():
    artifact, _, candidate = make_pipeline_result()

    hub = approve_candidate(candidate)

    raw = hub._knowledge.recall(
        "research task",
    )

    assert isinstance(raw, str)
    assert raw

    records = json.loads(raw)

    assert isinstance(records, list)
    assert records[0]["candidate_id"] == artifact.artifact_id


def test_recall_and_recall_records_return_same_matches():
    _, _, candidate = make_pipeline_result()

    hub = approve_candidate(candidate)

    identity_records = hub._knowledge.recall_records(
        "research task",
    )

    legacy_records = json.loads(
        hub._knowledge.recall(
            "research task",
        )
    )

    # JSON serialization normalizes tuples into lists. Compare the
    # identity-preserving records after the same JSON-compatible
    # normalization used by the legacy recall() contract.
    normalized_identity_records = json.loads(
        json.dumps(
            identity_records,
            ensure_ascii=False,
        )
    )

    assert normalized_identity_records == legacy_records


def test_unapproved_records_are_not_returned():
    _, _, candidate = make_pipeline_result()

    hub = make_hub()

    assert hub.stage_learning(candidate) is True

    records = hub._knowledge.recall_records(
        "research task",
    )

    assert records == []


def test_low_confidence_records_are_not_returned():
    _, _, candidate = make_pipeline_result()

    hub = approve_candidate(candidate)

    stored = hub._knowledge._entries[-1]

    stored["confidence"] = 0.40
    stored["confidence_score"] = 40.0

    records = hub._knowledge.recall_records(
        "research task",
        min_confidence=0.7,
    )

    assert records == []



