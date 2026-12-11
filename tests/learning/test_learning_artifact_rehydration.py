import copy

import pytest

from core.learning.learning_artifacts import LearningArtifact
from core.learning.experience_lesson_adapter import ExperienceLessonAdapter


def make_artifact():
    return LearningArtifact(
        artifact_id="artifact-rehydrate-001",
        artifact_type="strategy",
        principle="Reuse the validated workflow for this task class.",
        strategy="inspect -> validate -> execute",
        task_class="research_task",
        conditions=("web_available",),
        applicability=("standard research requests",),
        exclusions=("restricted cases",),
        expected_outcome="task completed successfully",
        failure_warnings=("avoid unsupported assumptions",),
        source_experience_ids=("exp-1", "exp-2", "exp-3"),
        evidence_ids=("evidence-1", "evidence-2", "evidence-3"),
        confidence=0.85,
        historical_sample_count=3,
        historical_success_count=3,
        historical_failure_count=0,
        utility=1.0,
        retrieval_count=4,
        application_count=2,
        success_count=2,
        failure_count=0,
        status="approved",
        version=2,
        supersedes_artifact_id="artifact-rehydrate-000",
        metadata={
            "builder": "ExperienceLearner",
            "builder_version": "1.0",
            "evidence_occurrences": 3,
        },
    )


def test_c5a_persisted_metadata_can_rehydrate_canonical_artifact():
    artifact = make_artifact()

    metadata = ExperienceLessonAdapter()._learning_artifact_metadata(
        artifact
    )

    rehydrated = LearningArtifact.from_dict(metadata)

    assert rehydrated == artifact


def test_c5a_rehydration_preserves_historical_and_application_counters():
    artifact = make_artifact()

    metadata = ExperienceLessonAdapter()._learning_artifact_metadata(
        artifact
    )

    rehydrated = LearningArtifact.from_dict(metadata)

    assert rehydrated.historical_sample_count == 3
    assert rehydrated.historical_success_count == 3
    assert rehydrated.historical_failure_count == 0

    assert rehydrated.application_count == 2
    assert rehydrated.success_count == 2
    assert rehydrated.failure_count == 0


def test_c5a_rehydration_does_not_alias_persisted_metadata():
    artifact = make_artifact()

    metadata = ExperienceLessonAdapter()._learning_artifact_metadata(
        artifact
    )

    persisted = copy.deepcopy(metadata)

    rehydrated = LearningArtifact.from_dict(persisted)

    persisted["metadata"]["builder"] = "tampered"
    persisted["conditions"].append("tampered-condition")

    assert rehydrated.metadata["builder"] == "ExperienceLearner"
    assert "tampered-condition" not in rehydrated.conditions


def test_c5a_invalid_persisted_metadata_fails_closed():
    with pytest.raises((TypeError, ValueError)):
        LearningArtifact.from_dict(
            {
                "artifact_id": "artifact-invalid",
            }
        )
