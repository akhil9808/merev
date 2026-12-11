import pytest

from core.agent_loop import AgentLoop
from core.learning.learning_artifacts import (
    ExperienceRecord,
    LearningArtifact,
    MemoryUseRecord,
    OutcomeRecord,
)


class RecordingMemoryHub:
    def __init__(self, artifacts):
        self.artifacts = {
            artifact.artifact_id: artifact
            for artifact in artifacts
        }
        self.calls = []

    def get_approved_experience_lessons(self):
        return [
            {
                "type": "experience_lesson",
                "status": "approved",
                "learning_artifact": {
                    "artifact_id": artifact.artifact_id,
                    "artifact_type": artifact.artifact_type,
                    "principle": artifact.principle,
                    "strategy": artifact.strategy,
                    "task_class": artifact.task_class,
                    "conditions": list(artifact.conditions),
                    "applicability": list(artifact.applicability),
                    "exclusions": list(artifact.exclusions),
                    "expected_outcome": artifact.expected_outcome,
                    "failure_warnings": list(artifact.failure_warnings),
                    "utility": artifact.utility,
                    "version": artifact.version,
                    "source_experience_ids": list(
                        artifact.source_experience_ids
                    ),
                    "evidence_ids": list(artifact.evidence_ids),
                    "confidence": artifact.confidence,
                    "historical_sample_count": artifact.historical_sample_count,
                    "historical_success_count": artifact.historical_success_count,
                    "historical_failure_count": artifact.historical_failure_count,
                    "retrieval_count": artifact.retrieval_count,
                    "application_count": artifact.application_count,
                    "success_count": artifact.success_count,
                    "failure_count": artifact.failure_count,
                    "status": artifact.status,
                    "supersedes_artifact_id": artifact.supersedes_artifact_id,
                    "metadata": dict(artifact.metadata),
                },
            }
            for artifact in self.artifacts.values()
        ]

    def _apply_experience_artifact_outcome(
        self,
        *,
        artifact,
        memory_use,
        experience,
    ):
        self.calls.append(
            (
                artifact.artifact_id,
                memory_use.artifact_id,
                experience.experience_id,
                experience.outcome.status,
            )
        )
        return artifact


def make_artifact(artifact_id):
    return LearningArtifact(
        artifact_id=artifact_id,
        artifact_type="strategy",
        principle=f"principle-{artifact_id}",
        strategy=f"strategy-{artifact_id}",
        task_class="test",
        conditions=("condition",),
        applicability=("test",),
        exclusions=(),
        expected_outcome="success",
        failure_warnings=(),
        source_experience_ids=(
            "source-1",
            "source-2",
            "source-3",
        ),
        evidence_ids=(
            "evidence-1",
        ),
        confidence=0.9,
        historical_sample_count=2,
        historical_success_count=2,
        historical_failure_count=0,
        retrieval_count=1,
        application_count=0,
        success_count=0,
        failure_count=0,
        utility=1.0,
        status="approved",
    )


def make_experience(
    *,
    experience_id="experience-1",
    selected_artifact_ids=("artifact-1",),
    outcome_status="success",
):
    return ExperienceRecord(
        experience_id=experience_id,
        task_id="task-1",
        goal="test goal",
        context={"task_class": "test"},
        state={"state": "done"},
        actions=("action-1",),
        tools=(),
        retrieved_memory_ids=(
            "artifact-1",
            "artifact-2",
        ),
        selected_artifact_ids=selected_artifact_ids,
        outcome=OutcomeRecord(
            outcome_id=f"outcome-{experience_id}",
            status=outcome_status,
            goal_satisfied=(outcome_status == "success"),
            summary=f"Outcome: {outcome_status}",
        ),
        observations=(),
        execution_trace_ids=(),
        environment_fingerprint=None,
    )


def make_use(
    artifact_id,
    *,
    experience_id="experience-1",
):
    return MemoryUseRecord(
        use_id=f"memory-use:{experience_id}:{artifact_id}",
        artifact_id=artifact_id,
        experience_id=experience_id,
        retrieved=True,
        injected=True,
        referenced=True,
        influenced_action=True,
        context_match_score=1.0,
    )


def make_loop(hub):
    loop = object.__new__(AgentLoop)
    loop.memory_hub = hub
    loop._active_memory_use_records = []
    loop._active_selected_artifact_ids = ()
    return loop


def test_c5c_real_agentloop_applies_selected_outcome():
    artifact = make_artifact("artifact-1")
    hub = RecordingMemoryHub([artifact])
    loop = make_loop(hub)

    experience = make_experience(
        selected_artifact_ids=("artifact-1",),
        outcome_status="success",
    )

    use = make_use("artifact-1")

    loop._active_memory_use_records = [use]
    loop._active_selected_artifact_ids = ("artifact-1",)

    updated = loop._apply_active_experience_artifact_outcomes(
        experience
    )

    assert len(updated) == 1
    assert hub.calls == [
        (
            "artifact-1",
            "artifact-1",
            "experience-1",
            "success",
        )
    ]


def test_c5c_real_agentloop_does_not_apply_retrieved_but_unselected():
    artifact_1 = make_artifact("artifact-1")
    artifact_2 = make_artifact("artifact-2")

    hub = RecordingMemoryHub(
        [
            artifact_1,
            artifact_2,
        ]
    )

    loop = make_loop(hub)

    experience = make_experience(
        selected_artifact_ids=("artifact-1",),
    )

    loop._active_memory_use_records = [
        make_use("artifact-1"),
        make_use("artifact-2"),
    ]
    loop._active_selected_artifact_ids = ("artifact-1",)

    loop._apply_active_experience_artifact_outcomes(
        experience
    )

    assert hub.calls == [
        (
            "artifact-1",
            "artifact-1",
            "experience-1",
            "success",
        )
    ]


def test_c5c_real_agentloop_requires_completed_outcome():
    artifact = make_artifact("artifact-1")
    hub = RecordingMemoryHub([artifact])
    loop = make_loop(hub)

    experience = make_experience()

    incomplete = ExperienceRecord(
        experience_id=experience.experience_id,
        task_id=experience.task_id,
        goal=experience.goal,
        context=experience.context,
        state=experience.state,
        actions=experience.actions,
        tools=experience.tools,
        retrieved_memory_ids=experience.retrieved_memory_ids,
        selected_artifact_ids=experience.selected_artifact_ids,
        outcome=None,
        observations=experience.observations,
        execution_trace_ids=experience.execution_trace_ids,
        environment_fingerprint=experience.environment_fingerprint,
    )

    loop._active_memory_use_records = [
        make_use("artifact-1")
    ]

    updated = loop._apply_active_experience_artifact_outcomes(
        incomplete
    )

    assert updated == ()
    assert hub.calls == []


def test_c5c_real_agentloop_requires_matching_experience_id():
    artifact = make_artifact("artifact-1")
    hub = RecordingMemoryHub([artifact])
    loop = make_loop(hub)

    experience = make_experience(
        experience_id="experience-1"
    )

    mismatched_use = make_use(
        "artifact-1",
        experience_id="different-experience",
    )

    loop._active_memory_use_records = [
        mismatched_use
    ]

    updated = loop._apply_active_experience_artifact_outcomes(
        experience
    )

    assert updated == ()
    assert hub.calls == []


def test_c5c_real_agentloop_processes_multiple_selected_artifacts_deterministically():
    artifact_a = make_artifact("artifact-a")
    artifact_b = make_artifact("artifact-b")

    hub = RecordingMemoryHub(
        [
            artifact_a,
            artifact_b,
        ]
    )

    loop = make_loop(hub)

    experience = make_experience(
        selected_artifact_ids=(
            "artifact-b",
            "artifact-a",
        ),
    )

    loop._active_memory_use_records = [
        make_use("artifact-b"),
        make_use("artifact-a"),
    ]

    loop._active_selected_artifact_ids = (
        "artifact-b",
        "artifact-a",
    )

    loop._apply_active_experience_artifact_outcomes(
        experience
    )

    assert hub.calls == [
        (
            "artifact-b",
            "artifact-b",
            "experience-1",
            "success",
        ),
        (
            "artifact-a",
            "artifact-a",
            "experience-1",
            "success",
        ),
    ]
