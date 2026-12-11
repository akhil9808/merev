from core.agent_loop import AgentLoop
from core.learning.learning_artifacts import (
    ExperienceRecord,
    MemoryUseRecord,
)
from core.learning.memory_use_tracker import MemoryUseTracker


def make_loop():
    loop = object.__new__(AgentLoop)
    loop.memory_use_tracker = MemoryUseTracker()
    loop._active_memory_use_records = []
    loop._active_selected_artifact_ids = ()
    loop._active_plan_identity_context = []
    return loop


def make_experience(
    *,
    experience_id="exp-c4",
    selected_artifact_ids=(),
):
    return ExperienceRecord(
        experience_id=experience_id,
        task_id="task-c4",
        goal="Complete the C-4 runtime correlation task",
        context={"task_class": "c4_test"},
        selected_artifact_ids=selected_artifact_ids,
    )


def make_memory_use(
    *,
    use_id,
    artifact_id,
    retrieved=True,
    injected=False,
    referenced=False,
    influenced_action=False,
    experience_id=None,
):
    return MemoryUseRecord(
        use_id=use_id,
        artifact_id=artifact_id,
        experience_id=experience_id,
        retrieved=retrieved,
        injected=injected,
        referenced=referenced,
        influenced_action=influenced_action,
        context_match_score=0.85,
    )


def test_c4_runtime_attaches_selected_memory_use_to_experience():
    loop = make_loop()

    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )
    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )

    loop._active_memory_use_records = [use]

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert len(attached) == 1
    assert attached[0].use_id == "use-alpha"
    assert attached[0].artifact_id == "artifact-alpha"
    assert attached[0].experience_id == "exp-c4"


def test_c4_runtime_keeps_nonselected_retrieval_unattached():
    loop = make_loop()

    selected = make_memory_use(
        use_id="use-selected",
        artifact_id="artifact-alpha",
    )
    retrieved_only = make_memory_use(
        use_id="use-retrieved-only",
        artifact_id="artifact-beta",
    )
    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )

    loop._active_memory_use_records = [
        selected,
        retrieved_only,
    ]

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    attached_ids = {
        record.artifact_id
        for record in attached
    }

    active_by_id = {
        record.artifact_id: record
        for record in loop._active_memory_use_records
    }

    assert attached_ids == {"artifact-alpha"}
    assert active_by_id["artifact-alpha"].experience_id == "exp-c4"
    assert active_by_id["artifact-beta"].experience_id is None


def test_c4_runtime_requires_explicit_experience_selection():
    loop = make_loop()

    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )
    experience = make_experience(
        selected_artifact_ids=(),
    )

    loop._active_memory_use_records = [use]

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert attached == ()
    assert loop._active_memory_use_records[0].experience_id is None


def test_c4_runtime_attaches_multiple_selected_artifacts_independently():
    loop = make_loop()

    alpha = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )
    beta = make_memory_use(
        use_id="use-beta",
        artifact_id="artifact-beta",
    )

    experience = make_experience(
        selected_artifact_ids=(
            "artifact-alpha",
            "artifact-beta",
        ),
    )

    loop._active_memory_use_records = [
        alpha,
        beta,
    ]

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert {
        record.artifact_id
        for record in attached
    } == {
        "artifact-alpha",
        "artifact-beta",
    }

    assert all(
        record.experience_id == "exp-c4"
        for record in attached
    )


def test_c4_runtime_preserves_memory_use_state_during_attachment():
    loop = make_loop()

    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
        retrieved=True,
        injected=False,
        referenced=False,
        influenced_action=False,
    )

    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )

    loop._active_memory_use_records = [use]

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    record = attached[0]

    assert record.retrieved is True
    assert record.injected is False
    assert record.referenced is False
    assert record.influenced_action is False
    assert record.context_match_score == 0.85


def test_c4_runtime_attachment_does_not_mutate_original_memory_use():
    loop = make_loop()

    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )
    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )

    loop._active_memory_use_records = [use]

    original = loop._active_memory_use_records[0]

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert attached[0] is not original
    assert original.experience_id is None
    assert attached[0].experience_id == "exp-c4"


def test_c4_runtime_attachment_does_not_modify_experience_selection():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )
    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )

    loop._active_memory_use_records = [use]

    before = experience.selected_artifact_ids

    loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert experience.selected_artifact_ids == before
    assert experience.selected_artifact_ids == (
        "artifact-alpha",
    )


def test_c4_runtime_attachment_does_not_apply_outcome():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )
    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )

    loop._active_memory_use_records = [use]

    before = use

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert attached[0].experience_id == "exp-c4"
    assert attached[0].use_id == before.use_id
    assert attached[0].artifact_id == before.artifact_id


def test_c4_runtime_does_not_infer_attachment_from_plan_identity():
    loop = make_loop()

    loop._active_plan_identity_context = [
        {
            "artifact_id": "artifact-alpha",
            "lesson": "Known strategy",
        }
    ]

    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )
    experience = make_experience(
        selected_artifact_ids=(),
    )

    loop._active_memory_use_records = [use]

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert attached == ()
    assert loop._active_memory_use_records[0].experience_id is None


def test_c4_runtime_empty_memory_use_state_fails_closed():
    loop = make_loop()

    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )

    loop._active_memory_use_records = []

    attached = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert attached == ()
    assert loop._active_memory_use_records == []


def test_c4_runtime_missing_experience_fails_closed():
    loop = make_loop()

    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
    )

    loop._active_memory_use_records = [use]

    attached = loop._attach_active_memory_uses_to_experience(
        None
    )

    assert attached == ()
    assert loop._active_memory_use_records[0].experience_id is None


def test_c4_runtime_already_attached_same_experience_is_idempotent():
    loop = make_loop()

    use = make_memory_use(
        use_id="use-alpha",
        artifact_id="artifact-alpha",
        experience_id="exp-c4",
    )

    experience = make_experience(
        selected_artifact_ids=("artifact-alpha",),
    )

    loop._active_memory_use_records = [use]

    first = loop._attach_active_memory_uses_to_experience(
        experience
    )
    second = loop._attach_active_memory_uses_to_experience(
        experience
    )

    assert first == second
    assert len(second) == 1
    assert second[0].experience_id == "exp-c4"
