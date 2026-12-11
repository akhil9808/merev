import pytest

from core.learning.learning_artifacts import (
    ExperienceRecord,
    MemoryUseRecord,
)
from core.learning.memory_use_tracker import MemoryUseTracker


def make_experience(
    *,
    experience_id="experience:c4-001",
    selected_artifact_ids=("artifact:alpha",),
):
    return ExperienceRecord(
        experience_id=experience_id,
        task_id="task:c4-001",
        goal="C-4 attachment test",
        selected_artifact_ids=selected_artifact_ids,
    )


def make_memory_use(
    *,
    artifact_id="artifact:alpha",
    experience_id=None,
    retrieved=True,
    injected=False,
    referenced=False,
    influenced_action=False,
):
    return MemoryUseRecord(
        use_id=f"use:{artifact_id}",
        artifact_id=artifact_id,
        experience_id=experience_id,
        retrieved=retrieved,
        injected=injected,
        referenced=referenced,
        influenced_action=influenced_action,
    )


def test_c4_attach_selected_artifact_to_experience():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha"
    )

    experience = make_experience(
        selected_artifact_ids=("artifact:alpha",)
    )

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached.experience_id == (
        experience.experience_id
    )

    assert attached.artifact_id == (
        "artifact:alpha"
    )


def test_c4_attachment_requires_selected_artifact_identity():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha"
    )

    experience = make_experience(
        selected_artifact_ids=("artifact:beta",)
    )

    with pytest.raises(
        ValueError,
        match="selected_artifact_ids",
    ):
        tracker.attach_experience(
            memory_use,
            experience,
        )


def test_c4_retrieval_only_artifact_cannot_be_attached():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:retrieved-only",
        retrieved=True,
    )

    experience = make_experience(
        selected_artifact_ids=()
    )

    with pytest.raises(
        ValueError,
        match="selected_artifact_ids",
    ):
        tracker.attach_experience(
            memory_use,
            experience,
        )


def test_c4_attachment_preserves_retrieval_state():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha",
        retrieved=True,
        injected=False,
        referenced=False,
        influenced_action=False,
    )

    experience = make_experience()

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached.retrieved is True
    assert attached.injected is False
    assert attached.referenced is False
    assert attached.influenced_action is False


def test_c4_attachment_does_not_create_reference_evidence():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha",
        referenced=False,
    )

    experience = make_experience()

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached.referenced is False


def test_c4_attachment_does_not_create_influence_evidence():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha",
        influenced_action=False,
    )

    experience = make_experience()

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached.influenced_action is False


def test_c4_attachment_does_not_create_injection_evidence():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha",
        injected=False,
    )

    experience = make_experience()

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached.injected is False


def test_c4_attachment_does_not_mutate_original_memory_use():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha",
        experience_id=None,
    )

    experience = make_experience()

    original_experience_id = (
        memory_use.experience_id
    )

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert (
        memory_use.experience_id
        == original_experience_id
        == None
    )

    assert (
        attached.experience_id
        == experience.experience_id
    )

    assert attached is not memory_use


def test_c4_attachment_preserves_use_id_and_artifact_id():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha"
    )

    experience = make_experience()

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached.use_id == memory_use.use_id
    assert attached.artifact_id == (
        memory_use.artifact_id
    )


def test_c4_already_attached_same_experience_is_idempotent():
    tracker = MemoryUseTracker()

    experience = make_experience()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha",
        experience_id=experience.experience_id,
    )

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached is memory_use
    assert attached.experience_id == (
        experience.experience_id
    )


def test_c4_already_attached_different_experience_is_rejected():
    tracker = MemoryUseTracker()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha",
        experience_id="experience:other",
    )

    experience = make_experience(
        experience_id="experience:c4-current",
    )

    with pytest.raises(
        ValueError,
        match="different experience",
    ):
        tracker.attach_experience(
            memory_use,
            experience,
        )


def test_c4_multiple_selected_artifacts_can_attach_independently():
    tracker = MemoryUseTracker()

    experience = make_experience(
        selected_artifact_ids=(
            "artifact:alpha",
            "artifact:beta",
        )
    )

    alpha_use = make_memory_use(
        artifact_id="artifact:alpha"
    )

    beta_use = make_memory_use(
        artifact_id="artifact:beta"
    )

    alpha_attached = tracker.attach_experience(
        alpha_use,
        experience,
    )

    beta_attached = tracker.attach_experience(
        beta_use,
        experience,
    )

    assert alpha_attached.experience_id == (
        experience.experience_id
    )

    assert beta_attached.experience_id == (
        experience.experience_id
    )

    assert alpha_attached.artifact_id == (
        "artifact:alpha"
    )

    assert beta_attached.artifact_id == (
        "artifact:beta"
    )


def test_c4_nonselected_artifact_is_not_attached_when_other_artifact_is_selected():
    tracker = MemoryUseTracker()

    experience = make_experience(
        selected_artifact_ids=("artifact:selected",)
    )

    retrieved_use = make_memory_use(
        artifact_id="artifact:retrieved-only"
    )

    with pytest.raises(
        ValueError,
        match="selected_artifact_ids",
    ):
        tracker.attach_experience(
            retrieved_use,
            experience,
        )


def test_c4_attachment_does_not_require_outcome():
    tracker = MemoryUseTracker()

    experience = ExperienceRecord(
        experience_id="experience:c4-no-outcome",
        task_id="task:c4-no-outcome",
        goal="Attachment before outcome",
        selected_artifact_ids=("artifact:alpha",),
        outcome=None,
    )

    memory_use = make_memory_use(
        artifact_id="artifact:alpha"
    )

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    assert attached.experience_id == (
        experience.experience_id
    )


def test_c4_attachment_is_not_an_outcome_operation():
    tracker = MemoryUseTracker()

    experience = make_experience()

    memory_use = make_memory_use(
        artifact_id="artifact:alpha"
    )

    attached = tracker.attach_experience(
        memory_use,
        experience,
    )

    # C-4 establishes association only.
    # It must not mutate or create an outcome.
    assert experience.outcome is None
    assert attached.experience_id == (
        experience.experience_id
    )
