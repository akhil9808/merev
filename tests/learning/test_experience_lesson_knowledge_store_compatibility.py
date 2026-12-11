from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from core.learning.experience_evaluator import (
    ExperienceEvaluationResult,
)
from core.learning.experience_lesson_adapter import (
    ExperienceLessonAdapter,
)
from core.learning.learning_artifacts import LearningArtifact
from core.memory.stores.knowledge_store import KnowledgeStore


def _artifact(
    *,
    historical_success_count: int = 3,
    historical_failure_count: int = 1,
) -> LearningArtifact:
    experience_ids = (
        "exp-1",
        "exp-2",
        "exp-3",
        "exp-4",
    )

    historical_sample_count = (
        historical_success_count
        + historical_failure_count
    )

    return LearningArtifact(
        artifact_id="artifact-email-triage-compat",
        artifact_type="strategy",
        principle=(
            "Reuse the observed action sequence for repeated "
            "email triage tasks."
        ),
        strategy="inspect -> classify -> respond",
        task_class="email_triage",
        conditions=("task_class=email_triage",),
        applicability=(
            "email triage tasks with standard routing",
        ),
        exclusions=("non-standard escalation cases",),
        expected_outcome="email processed successfully",
        failure_warnings=(
            "avoid automatic response for uncertain cases",
        ),
        source_experience_ids=experience_ids,
        evidence_ids=(
            "evidence-1",
            "evidence-2",
            "evidence-3",
            "evidence-4",
        ),
        confidence=0.85,
        historical_sample_count=historical_sample_count,
        historical_success_count=historical_success_count,
        historical_failure_count=historical_failure_count,
        utility=(
            historical_success_count
            / historical_sample_count
        ),
        status="candidate",
        version=1,
    )


def _accepted_evaluation(
    artifact: LearningArtifact,
) -> ExperienceEvaluationResult:
    return ExperienceEvaluationResult(
        artifact_id=artifact.artifact_id,
        decision="accepted",
        evaluation_confidence=0.90,
        evidence_score=1.0,
        consistency_score=0.95,
        utility_score=0.90,
        applicability_score=1.0,
        reasons=(
            "artifact_meets_current_experience_evaluation_policy",
        ),
        evaluator="deterministic_experience_artifact_evaluator",
        evaluated_at="2026-10-03T00:00:00+00:00",
        metadata={
            "acceptance_threshold": 0.70,
            "review_threshold": 0.45,
        },
    )


def test_adapter_output_is_accepted_by_real_knowledge_store():
    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    candidate = (
        ExperienceLessonAdapter()
        .to_experience_lesson(
            artifact,
            evaluation,
        )
    )

    with TemporaryDirectory() as tmpdir:
        store_path = Path(tmpdir) / "knowledge.json"
        store = KnowledgeStore(str(store_path))

        result = store.add(candidate)

        assert result is True
        assert len(store._entries) == 1

        stored = store._entries[0]

        assert stored["type"] == "experience_lesson"
        assert stored["candidate_id"] == artifact.artifact_id
        assert stored["status"] == "candidate"
        assert stored["sample_size"] == 4
        assert stored["success_count"] == 3
        assert stored["failure_count"] == 1
        assert stored["success_rate"] == pytest.approx(0.75)
        assert stored["confidence_score"] == 85
        assert stored["evaluation_decision"] == "accepted"

        assert stored["supporting_experience_ids"] == [
            "exp-1",
            "exp-2",
            "exp-3",
            "exp-4",
        ]


def test_real_knowledge_store_rejects_insufficient_sample():
    artifact = LearningArtifact(
        artifact_id="artifact-too-small",
        artifact_type="strategy",
        principle="Reusable strategy with insufficient evidence.",
        strategy="inspect -> act",
        task_class="test_task",
        conditions=("test_task",),
        applicability=("test_task",),
        exclusions=(),
        expected_outcome="successful execution",
        failure_warnings=(),
        source_experience_ids=("exp-1", "exp-2"),
        evidence_ids=("ev-1", "ev-2"),
        confidence=0.90,
        application_count=2,
        success_count=2,
        failure_count=0,
        utility=1.0,
        status="candidate",
        version=1,
    )

    evaluation = ExperienceEvaluationResult(
        artifact_id=artifact.artifact_id,
        decision="accepted",
        evaluation_confidence=0.90,
        evidence_score=1.0,
        consistency_score=1.0,
        utility_score=1.0,
        applicability_score=1.0,
        reasons=("test_acceptance",),
    )

    adapter = ExperienceLessonAdapter()

    with pytest.raises(ValueError, match="3"):
        adapter.to_experience_lesson(
            artifact,
            evaluation,
        )


def test_compatibility_does_not_touch_production_storage():
    artifact = _artifact()
    evaluation = _accepted_evaluation(artifact)

    candidate = (
        ExperienceLessonAdapter()
        .to_experience_lesson(
            artifact,
            evaluation,
        )
    )

    with TemporaryDirectory() as tmpdir:
        store_path = Path(tmpdir) / "knowledge.json"
        store = KnowledgeStore(str(store_path))

        assert store.path == str(store_path)
        assert store._entries == []

        assert store.add(candidate) is True

        assert store.path == str(store_path)
        assert store._entries
        assert store_path.exists()
