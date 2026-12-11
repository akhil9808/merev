from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from core.learning.learning_artifacts import LearningArtifact
from core.learning.experience_lesson_adapter import ExperienceLessonAdapter
from core.memory.stores.knowledge_store import KnowledgeStore


def make_artifact(
    *,
    artifact_id="artifact-c5b",
    application_count=0,
    success_count=0,
    failure_count=0,
    utility=0.75,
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
        retrieval_count=4,
        application_count=application_count,
        success_count=success_count,
        failure_count=failure_count,
        utility=utility,
        status="approved",
        version=1,
        metadata={"origin": "c5b-test"},
    )


def make_stored_lesson(artifact):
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


def make_store(tmpdir):
    path = Path(tmpdir) / "knowledge.json"
    return KnowledgeStore(str(path))


def test_c5b_can_replace_existing_approved_artifact():
    original = make_artifact()
    updated = make_artifact(
        application_count=4,
        success_count=3,
        failure_count=1,
        utility=0.82,
    )

    store = make_store(TemporaryDirectory().name)

    entry = make_stored_lesson(original)
    assert store.add(entry) is True

    replaced = store.replace_approved_experience_artifact(
        updated
    )

    assert replaced is True

    stored = [
        item
        for item in store._entries
        if item.get("candidate_id") == original.artifact_id
    ]

    assert len(stored) == 1
    assert stored[0]["status"] == "approved"
    assert (
        stored[0]["learning_artifact"]["application_count"]
        == 4
    )
    assert (
        stored[0]["learning_artifact"]["success_count"]
        == 3
    )
    assert (
        stored[0]["learning_artifact"]["failure_count"]
        == 1
    )
    assert (
        stored[0]["learning_artifact"]["utility"]
        == pytest.approx(0.82)
    )


def test_c5b_replacement_does_not_append_duplicate_entry():
    original = make_artifact()
    updated = make_artifact(
        application_count=1,
        success_count=1,
        failure_count=0,
        utility=0.91,
    )

    with TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)

        assert store.add(make_stored_lesson(original)) is True
        before = len(store._entries)

        assert (
            store.replace_approved_experience_artifact(
                updated
            )
            is True
        )

        assert len(store._entries) == before


def test_c5b_replacement_preserves_legacy_historical_evidence():
    original = make_artifact()

    updated = make_artifact(
        application_count=5,
        success_count=4,
        failure_count=1,
        utility=0.80,
    )

    with TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)

        original_entry = make_stored_lesson(original)
        assert store.add(original_entry) is True

        assert (
            store.replace_approved_experience_artifact(
                updated
            )
            is True
        )

        stored = store._entries[0]

        assert stored["supporting_experience_ids"] == [
            "exp-1",
            "exp-2",
            "exp-3",
        ]
        assert stored["success_count"] == 3
        assert stored["failure_count"] == 0
        assert stored["sample_size"] == 3
        assert stored["status"] == "approved"


def test_c5b_missing_artifact_fails_closed():
    artifact = make_artifact(
        artifact_id="artifact-does-not-exist"
    )

    with TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)

        with pytest.raises((KeyError, ValueError)):
            store.replace_approved_experience_artifact(
                artifact
            )


def test_c5b_non_approved_artifact_cannot_be_replaced():
    artifact = make_artifact()

    with TemporaryDirectory() as tmpdir:
        store = make_store(tmpdir)

        entry = make_stored_lesson(artifact)
        entry["status"] = "pending_review"

        assert store.add(entry) is True

        with pytest.raises((PermissionError, ValueError)):
            store.replace_approved_experience_artifact(
                artifact
            )


def test_c5b_persisted_replacement_survives_reload():
    original = make_artifact()

    updated = make_artifact(
        application_count=7,
        success_count=6,
        failure_count=1,
        utility=0.86,
    )

    with TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "knowledge.json"

        store = KnowledgeStore(str(path))
        assert store.add(make_stored_lesson(original)) is True

        assert (
            store.replace_approved_experience_artifact(
                updated
            )
            is True
        )

        reloaded = KnowledgeStore(str(path))

        stored = [
            item
            for item in reloaded._entries
            if item.get("candidate_id")
            == original.artifact_id
        ]

        assert len(stored) == 1

        canonical = stored[0]["learning_artifact"]

        assert canonical["application_count"] == 7
        assert canonical["success_count"] == 6
        assert canonical["failure_count"] == 1
        assert canonical["utility"] == pytest.approx(0.86)

