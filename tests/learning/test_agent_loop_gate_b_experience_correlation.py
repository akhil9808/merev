from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.agent_loop import AgentLoop
from core.learning.learning_artifacts import MemoryUseRecord
from core.reflection.reflection_engine import (
    QualityScore,
    ReflectionRecord,
)


def make_reflection(
    *,
    trace_id: str = "trace-gate-b-001",
    goal_satisfied: bool = True,
    quality_score: float = 0.9,
):
    return ReflectionRecord(
        trace_id=trace_id,
        quality_score=QualityScore(
            overall_score=quality_score,
            confidence_score=0.9,
            usefulness_score=0.9,
            efficiency_score=0.9,
            schema_compliance_score=1.0,
        ),
        failure_analysis=None,
        goal_satisfied=goal_satisfied,
        confidence_verified=True,
        observations=("gate-b-observation",),
        capability_type="tool_execution",
        tool_id="test_tool",
    )


def make_loop():
    """
    Build only the minimum AgentLoop object state required by
    _build_experience_from_reflection().

    This intentionally avoids starting the full runtime.
    """
    loop = AgentLoop.__new__(AgentLoop)

    loop.memory_use_tracker = SimpleNamespace()

    loop._active_memory_use_records = []
    loop._active_experience_record = None

    return loop


def make_memory_use(
    artifact_id: str,
    *,
    retrieved: bool = True,
):
    return MemoryUseRecord(
        use_id=f"memory-use:test:{artifact_id}",
        artifact_id=artifact_id,
        experience_id=None,
        retrieved=retrieved,
        injected=False,
        referenced=False,
        influenced_action=False,
        context_match_score=None,
    )


def test_gate_b_creates_experience_from_reflection():
    loop = make_loop()

    reflection = make_reflection(
        trace_id="trace-gate-b-create",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-create",
        goal="Test Gate B experience creation",
    )

    assert experience is not None
    assert experience.task_id == "task-gate-b-create"
    assert experience.goal == "Test Gate B experience creation"
    assert experience.experience_id == "experience:trace-gate-b-create"


def test_gate_b_preserves_retrieved_artifact_identity():
    loop = make_loop()

    loop._active_memory_use_records = [
        make_memory_use("artifact-a"),
        make_memory_use("artifact-b"),
    ]

    reflection = make_reflection(
        trace_id="trace-gate-b-retrieval",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-retrieval",
        goal="Test retrieved artifact preservation",
    )

    assert experience is not None

    assert experience.retrieved_memory_ids == (
        "artifact-a",
        "artifact-b",
    )


def test_gate_b_deduplicates_retrieved_artifact_ids():
    loop = make_loop()

    loop._active_memory_use_records = [
        make_memory_use("artifact-a"),
        make_memory_use("artifact-a"),
        make_memory_use("artifact-b"),
    ]

    reflection = make_reflection(
        trace_id="trace-gate-b-dedupe",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-dedupe",
        goal="Test retrieved artifact deduplication",
    )

    assert experience is not None

    assert experience.retrieved_memory_ids == (
        "artifact-a",
        "artifact-b",
    )


def test_gate_b_does_not_convert_retrieval_into_selection():
    loop = make_loop()

    loop._active_memory_use_records = [
        make_memory_use("artifact-selected-looking"),
    ]

    reflection = make_reflection(
        trace_id="trace-gate-b-selection",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-selection",
        goal="Test retrieval is not selection",
    )

    assert experience is not None

    assert experience.retrieved_memory_ids == (
        "artifact-selected-looking",
    )

    assert experience.selected_artifact_ids == ()


def test_gate_b_does_not_claim_memory_influence():
    loop = make_loop()

    loop._active_memory_use_records = [
        make_memory_use("artifact-no-influence"),
    ]

    reflection = make_reflection(
        trace_id="trace-gate-b-influence",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-influence",
        goal="Test memory influence remains unclaimed",
    )

    assert experience is not None

    assert experience.selected_artifact_ids == ()

    for record in loop._active_memory_use_records:
        assert record.injected is False
        assert record.referenced is False
        assert record.influenced_action is False


def test_gate_b_no_memory_still_creates_experience():
    loop = make_loop()

    loop._active_memory_use_records = []

    reflection = make_reflection(
        trace_id="trace-gate-b-no-memory",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-no-memory",
        goal="Test experience without retrieved memory",
    )

    assert experience is not None
    assert experience.retrieved_memory_ids == ()
    assert experience.selected_artifact_ids == ()


def test_gate_b_updates_active_experience_only():
    loop = make_loop()

    reflection = make_reflection(
        trace_id="trace-gate-b-active",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-active",
        goal="Test active experience state",
    )

    assert experience is not None
    assert loop._active_experience_record is experience


def test_gate_b_does_not_mutate_memory_use_records():
    loop = make_loop()

    original_records = [
        make_memory_use("artifact-immutable-a"),
        make_memory_use("artifact-immutable-b"),
    ]

    loop._active_memory_use_records = original_records

    reflection = make_reflection(
        trace_id="trace-gate-b-immutable",
    )

    experience = loop._build_experience_from_reflection(
        reflection=reflection,
        task_id="task-gate-b-immutable",
        goal="Test memory use immutability",
    )

    assert experience is not None

    assert loop._active_memory_use_records is original_records

    for record in original_records:
        assert record.experience_id is None
        assert record.retrieved is True
        assert record.injected is False
        assert record.referenced is False
        assert record.influenced_action is False


def test_gate_b_invalid_identity_fails_closed():
    loop = make_loop()

    reflection = make_reflection(
        trace_id="trace-gate-b-invalid",
    )

    assert (
        loop._build_experience_from_reflection(
            reflection=reflection,
            task_id="",
            goal="Valid goal",
        )
        is None
    )

    assert (
        loop._build_experience_from_reflection(
            reflection=reflection,
            task_id="valid-task",
            goal="",
        )
        is None
    )

    assert loop._active_experience_record is None


def test_gate_b_none_reflection_fails_closed():
    loop = make_loop()

    experience = loop._build_experience_from_reflection(
        reflection=None,
        task_id="task-gate-b-none",
        goal="Reflection is unavailable",
    )

    assert experience is None
    assert loop._active_experience_record is None


def test_gate_b_failure_does_not_escape_helper_boundary():
    loop = make_loop()

    loop._active_memory_use_records = [
        make_memory_use("artifact-failure"),
    ]

    reflection = make_reflection(
        trace_id="trace-gate-b-failure",
    )

    import core.agent_loop as agent_loop_module

    original_adapter = (
        agent_loop_module.ReflectionToExperienceAdapter
    )

    class BrokenAdapter:
        def to_experience(self, *args, **kwargs):
            raise RuntimeError(
                "intentional Gate B test failure"
            )

    agent_loop_module.ReflectionToExperienceAdapter = (
        BrokenAdapter
    )

    try:
        experience = loop._build_experience_from_reflection(
            reflection=reflection,
            task_id="task-gate-b-failure",
            goal="Test failure containment",
        )
    finally:
        agent_loop_module.ReflectionToExperienceAdapter = (
            original_adapter
        )

    assert experience is None
    assert loop._active_experience_record is None


if __name__ == "__main__":
    pytest.main([__file__, "-q"])


