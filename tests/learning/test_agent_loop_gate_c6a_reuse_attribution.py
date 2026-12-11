import pytest

from core.agent_loop import AgentLoop
from core.learning.learning_artifacts import (
    ExperienceRecord,
    MemoryUseRecord,
    OutcomeRecord,
)
from core.learning.memory_use_tracker import MemoryUseTracker


def make_use(
    artifact_id,
    *,
    experience_id=None,
    retrieved=True,
    injected=False,
    referenced=False,
    influenced_action=False,
):
    return MemoryUseRecord(
        use_id=f"use-{artifact_id}",
        artifact_id=artifact_id,
        experience_id=experience_id,
        retrieved=retrieved,
        injected=injected,
        referenced=referenced,
        influenced_action=influenced_action,
        context_match_score=1.0,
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
        context={"task_class": "reuse-test"},
        state={"state": "done"},
        actions=("action-1",),
        tools=("tool-1",),
        retrieved_memory_ids=(
            "artifact-1",
            "artifact-2",
        ),
        selected_artifact_ids=selected_artifact_ids,
        outcome=OutcomeRecord(
            outcome_id=f"outcome-{experience_id}",
            status=outcome_status,
            goal_satisfied=outcome_status == "success",
            summary=f"Outcome: {outcome_status}",
        ),
        observations=(),
        execution_trace_ids=(),
        environment_fingerprint=None,
    )


def make_loop():
    loop = object.__new__(AgentLoop)
    loop.memory_use_tracker = MemoryUseTracker()
    loop._active_memory_use_records = []
    loop._active_selected_artifact_ids = ()
    loop._active_plan_identity_context = ()
    return loop


# ------------------------------------------------------------
# MemoryUseTracker transition contract
# ------------------------------------------------------------

def test_c6a_tracker_can_record_injection_without_marking_influence():
    tracker = MemoryUseTracker()

    original = make_use(
        "artifact-1",
        experience_id="experience-1",
    )

    updated = tracker.mark_injected(original)

    assert updated.artifact_id == "artifact-1"
    assert updated.experience_id == "experience-1"
    assert updated.retrieved is True
    assert updated.injected is True
    assert updated.referenced is False
    assert updated.influenced_action is False

    assert original.injected is False
    assert original.influenced_action is False


def test_c6a_tracker_can_record_action_influence_only_for_selected_attached_use():
    tracker = MemoryUseTracker()

    experience = make_experience(
        selected_artifact_ids=("artifact-1",),
    )

    original = make_use(
        "artifact-1",
        experience_id=experience.experience_id,
        injected=True,
    )

    updated = tracker.mark_influenced_action(
        original,
        experience,
    )

    assert updated.injected is True
    assert updated.referenced is False
    assert updated.influenced_action is True
    assert original.influenced_action is False


def test_c6a_tracker_rejects_influence_for_unselected_artifact():
    tracker = MemoryUseTracker()

    experience = make_experience(
        selected_artifact_ids=("artifact-1",),
    )

    original = make_use(
        "artifact-2",
        experience_id=experience.experience_id,
        injected=True,
    )

    with pytest.raises(ValueError):
        tracker.mark_influenced_action(
            original,
            experience,
        )


def test_c6a_tracker_rejects_influence_without_experience_attachment():
    tracker = MemoryUseTracker()

    experience = make_experience()

    original = make_use(
        "artifact-1",
        experience_id=None,
        injected=True,
    )

    with pytest.raises(ValueError):
        tracker.mark_influenced_action(
            original,
            experience,
        )


# ------------------------------------------------------------
# AgentLoop execution attribution contract
# ------------------------------------------------------------

def test_c6a_agentloop_marks_influence_only_when_selected_artifact_executes():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=("artifact-1",),
    )

    loop._active_memory_use_records = [
        make_use(
            "artifact-1",
            experience_id=experience.experience_id,
            injected=True,
        )
    ]

    loop._active_selected_artifact_ids = ("artifact-1",)

    # Existing canonical plan identity seam:
    # position 0 corresponds to an executed step carrying artifact-1.
    loop._active_plan_identity_context = (
        "artifact-1",
    )

    results = [
        {
            "score": type(
                "Score",
                (),
                {
                    "success": True,
                },
            )()
        }
    ]

    updated = loop._mark_active_artifact_influence_from_execution(
        results,
        experience,
    )

    assert len(updated) == 1
    assert updated[0].artifact_id == "artifact-1"
    assert updated[0].injected is True
    assert updated[0].influenced_action is True


def test_c6a_agentloop_does_not_mark_retrieved_but_unselected_artifact():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=("artifact-1",),
    )

    loop._active_memory_use_records = [
        make_use(
            "artifact-1",
            experience_id=experience.experience_id,
            injected=True,
        ),
        make_use(
            "artifact-2",
            experience_id=experience.experience_id,
            injected=True,
        ),
    ]

    loop._active_selected_artifact_ids = ("artifact-1",)

    loop._active_plan_identity_context = (
        "artifact-2",
    )

    results = [
        {
            "score": type(
                "Score",
                (),
                {
                    "success": True,
                },
            )()
        }
    ]

    updated = loop._mark_active_artifact_influence_from_execution(
        results,
        experience,
    )

    assert updated == ()


def test_c6a_agentloop_does_not_treat_plan_identity_as_selection():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=(),
    )

    loop._active_memory_use_records = [
        make_use(
            "artifact-1",
            experience_id=experience.experience_id,
            injected=True,
        )
    ]

    loop._active_selected_artifact_ids = ()

    loop._active_plan_identity_context = (
        "artifact-1",
    )

    results = [
        {
            "score": type(
                "Score",
                (),
                {
                    "success": True,
                },
            )()
        }
    ]

    updated = loop._mark_active_artifact_influence_from_execution(
        results,
        experience,
    )

    assert updated == ()


def test_c6a_agentloop_preserves_influence_on_failed_executed_step():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=("artifact-1",),
        outcome_status="failure",
    )

    loop._active_memory_use_records = [
        make_use(
            "artifact-1",
            experience_id=experience.experience_id,
            injected=True,
        )
    ]

    loop._active_selected_artifact_ids = ("artifact-1",)

    loop._active_plan_identity_context = (
        "artifact-1",
    )

    results = [
        {
            "score": type(
                "Score",
                (),
                {
                    "success": False,
                },
            )()
        }
    ]

    updated = loop._mark_active_artifact_influence_from_execution(
        results,
        experience,
    )

    assert len(updated) == 1
    assert updated[0].influenced_action is True


def test_c6a_agentloop_processes_multiple_selected_artifacts_deterministically():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=(
            "artifact-b",
            "artifact-a",
        ),
    )

    loop._active_memory_use_records = [
        make_use(
            "artifact-b",
            experience_id=experience.experience_id,
            injected=True,
        ),
        make_use(
            "artifact-a",
            experience_id=experience.experience_id,
            injected=True,
        ),
    ]

    loop._active_selected_artifact_ids = (
        "artifact-b",
        "artifact-a",
    )

    loop._active_plan_identity_context = (
        "artifact-b",
        "artifact-a",
    )

    results = [
        {
            "score": type(
                "Score",
                (),
                {
                    "success": True,
                },
            )()
        },
        {
            "score": type(
                "Score",
                (),
                {
                    "success": True,
                },
            )()
        },
    ]

    updated = loop._mark_active_artifact_influence_from_execution(
        results,
        experience,
    )

    assert [
        item.artifact_id
        for item in updated
    ] == [
        "artifact-b",
        "artifact-a",
    ]

    assert all(
        item.influenced_action
        for item in updated
    )


def test_c6a_agentloop_does_not_infer_influence_from_retrieval_alone():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=(),
    )

    loop._active_memory_use_records = [
        make_use(
            "artifact-1",
            experience_id=experience.experience_id,
            injected=False,
        )
    ]

    loop._active_selected_artifact_ids = ()
    loop._active_plan_identity_context = ()

    results = []

    updated = loop._mark_active_artifact_influence_from_execution(
        results,
        experience,
    )

    assert updated == ()
