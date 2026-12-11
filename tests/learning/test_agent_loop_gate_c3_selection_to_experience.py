from types import SimpleNamespace

import core.agent_loop as agent_loop_module
from core.agent_loop import AgentLoop


def make_loop():
    loop = object.__new__(AgentLoop)

    loop._active_memory_use_records = []
    loop._active_selected_artifact_ids = ()
    loop._active_experience_record = None

    return loop


def make_reflection():
    return SimpleNamespace(
        trace_id="trace-gate-c3-001"
    )


def install_capturing_adapter(captured):
    original = agent_loop_module.ReflectionToExperienceAdapter

    class CapturingAdapter:
        def to_experience(self, reflection, **kwargs):
            captured["reflection"] = reflection
            captured["kwargs"] = kwargs

            return SimpleNamespace(
                experience_id="experience:gate-c3-test"
            )

    agent_loop_module.ReflectionToExperienceAdapter = (
        CapturingAdapter
    )

    return original


def restore_adapter(original):
    agent_loop_module.ReflectionToExperienceAdapter = original


def test_gate_c3_selected_artifact_reaches_experience_adapter():
    loop = make_loop()

    loop._active_selected_artifact_ids = (
        "artifact:alpha",
    )

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        experience = loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-selection",
            goal="Test selection transfer",
        )
    finally:
        restore_adapter(original)

    assert experience is not None

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == (
        "artifact:alpha",
    )


def test_gate_c3_multiple_selected_artifacts_are_preserved():
    loop = make_loop()

    loop._active_selected_artifact_ids = (
        "artifact:alpha",
        "artifact:beta",
    )

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-multiple",
            goal="Test multiple selection transfer",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == (
        "artifact:alpha",
        "artifact:beta",
    )


def test_gate_c3_no_selection_remains_empty():
    loop = make_loop()

    loop._active_selected_artifact_ids = ()

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-empty",
            goal="Test empty selection",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == ()


def test_gate_c3_retrieved_artifacts_do_not_become_selected():
    loop = make_loop()

    loop._active_memory_use_records = [
        SimpleNamespace(
            artifact_id="artifact:retrieved-only",
            retrieved=True,
            injected=False,
            referenced=False,
            influenced_action=False,
        )
    ]

    loop._active_selected_artifact_ids = ()

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-retrieval",
            goal="Ensure retrieval remains separate",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "retrieved_memory_ids"
    ] == (
        "artifact:retrieved-only",
    )

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == ()


def test_gate_c3_selected_state_is_distinct_from_retrieved_state():
    loop = make_loop()

    loop._active_memory_use_records = [
        SimpleNamespace(
            artifact_id="artifact:retrieved",
            retrieved=True,
            injected=False,
            referenced=False,
            influenced_action=False,
        )
    ]

    loop._active_selected_artifact_ids = (
        "artifact:selected",
    )

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-separation",
            goal="Test retrieval and selection separation",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "retrieved_memory_ids"
    ] == (
        "artifact:retrieved",
    )

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == (
        "artifact:selected",
    )


def test_gate_c3_plan_identity_context_does_not_create_selection():
    loop = make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:presented",
        }
    ]

    loop._active_selected_artifact_ids = ()

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-presented",
            goal="Presented artifact must not become selected",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == ()


def test_gate_c3_selection_state_is_not_mutated():
    loop = make_loop()

    original_selected = (
        "artifact:alpha",
        "artifact:beta",
    )

    loop._active_selected_artifact_ids = (
        *original_selected,
    )

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-immutable",
            goal="Test selection state immutability",
        )
    finally:
        restore_adapter(original)

    assert (
        loop._active_selected_artifact_ids
        == original_selected
    )


def test_gate_c3_memory_use_records_are_not_mutated():
    loop = make_loop()

    memory_record = SimpleNamespace(
        artifact_id="artifact:retrieved",
        retrieved=True,
        injected=False,
        referenced=False,
        influenced_action=False,
    )

    loop._active_memory_use_records = [
        memory_record
    ]

    loop._active_selected_artifact_ids = (
        "artifact:selected",
    )

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-memory-immutable",
            goal="Test memory use immutability",
        )
    finally:
        restore_adapter(original)

    assert memory_record.injected is False
    assert memory_record.referenced is False
    assert memory_record.influenced_action is False


def test_gate_c3_experience_builder_does_not_infer_selection_from_plan():
    loop = make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]

    loop._active_selected_artifact_ids = ()

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-plan",
            goal="Plan identity must not imply selection",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == ()


def test_gate_c3_selected_artifact_identity_is_not_equivalent_to_influence():
    loop = make_loop()

    loop._active_selected_artifact_ids = (
        "artifact:selected",
    )

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-influence",
            goal="Selection does not imply influence",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == (
        "artifact:selected",
    )

    assert loop._active_memory_use_records == []


def test_gate_c3_builder_passes_selection_as_experience_evidence_only():
    loop = make_loop()

    loop._active_selected_artifact_ids = (
        "artifact:alpha",
    )

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        experience = loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-evidence",
            goal="Selection becomes experience evidence",
        )
    finally:
        restore_adapter(original)

    assert experience is not None

    kwargs = captured["kwargs"]

    assert kwargs[
        "selected_artifact_ids"
    ] == (
        "artifact:alpha",
    )

    # C-3 does not claim actual use.
    assert "injected" not in kwargs
    assert "referenced" not in kwargs
    assert "influenced_action" not in kwargs
    assert "utility" not in kwargs
    assert "outcome" not in kwargs


def test_gate_c3_empty_or_missing_selection_fails_closed():
    loop = make_loop()

    if hasattr(
        loop,
        "_active_selected_artifact_ids"
    ):
        del loop._active_selected_artifact_ids

    captured = {}
    original = install_capturing_adapter(captured)

    try:
        loop._build_experience_from_reflection(
            reflection=make_reflection(),
            task_id="task-gate-c3-missing",
            goal="Missing selection must fail closed",
        )
    finally:
        restore_adapter(original)

    assert captured["kwargs"][
        "selected_artifact_ids"
    ] == ()
