import pytest

from core.learning.experience_adapter import (
    ReflectionToExperienceAdapter,
)
from core.reflection.reflection_engine import (
    FailureAnalysis,
    QualityScore,
    ReflectionRecord,
)


def make_success_reflection():
    return ReflectionRecord(
        trace_id="trace-success-001",
        quality_score=QualityScore(
            overall_score=0.90,
            confidence_score=0.85,
            usefulness_score=0.95,
            efficiency_score=0.90,
            schema_compliance_score=0.90,
        ),
        failure_analysis=None,
        goal_satisfied=True,
        confidence_verified=True,
        observations=(
            "Retrieved relevant memory",
            "Completed requested operation",
        ),
        capability_type="reasoning",
        tool_id="tool.search",
    )


def make_failure_reflection():
    return ReflectionRecord(
        trace_id="trace-failure-001",
        quality_score=QualityScore(
            overall_score=0.25,
            confidence_score=0.30,
            usefulness_score=0.10,
            efficiency_score=0.50,
            schema_compliance_score=0.40,
        ),
        failure_analysis=FailureAnalysis(
            error_code="TOOL_TIMEOUT",
            pipeline_stage="execution",
            root_cause="tool timeout",
            recoverable=True,
        ),
        goal_satisfied=False,
        confidence_verified=False,
        observations=(
            "Tool timed out",
        ),
        capability_type="execution",
        tool_id="tool.search",
    )


def test_success_reflection_maps_to_successful_experience():
    adapter = ReflectionToExperienceAdapter()

    experience = adapter.to_experience(
        make_success_reflection(),
        task_id="task-001",
        goal="Find the requested information",
    )

    assert experience.experience_id == (
        "experience:trace-success-001"
    )

    assert experience.task_id == "task-001"

    assert experience.goal == (
        "Find the requested information"
    )

    assert experience.outcome is not None
    assert experience.outcome.status == "success"
    assert experience.outcome.goal_satisfied is True

    assert experience.outcome.quality_score == 0.90
    assert experience.outcome.confidence_score == 0.85

    assert experience.tools == (
        "tool.search",
    )

    assert experience.execution_trace_ids == (
        "trace-success-001",
    )


def test_failure_reflection_maps_to_failed_experience():
    adapter = ReflectionToExperienceAdapter()

    experience = adapter.to_experience(
        make_failure_reflection(),
        task_id="task-002",
        goal="Complete the operation",
    )

    assert experience.outcome is not None

    assert experience.outcome.status == "failure"

    assert experience.outcome.goal_satisfied is False

    assert experience.outcome.failure_reason == (
        "tool timeout"
    )

    assert experience.context[
        "failure_pipeline_stage"
    ] == "execution"

    assert experience.context[
        "failure_recoverable"
    ] is True


def test_capability_type_is_preserved_as_context():
    adapter = ReflectionToExperienceAdapter()

    experience = adapter.to_experience(
        make_success_reflection(),
        task_id="task-003",
        goal="Test capability mapping",
    )

    assert experience.context[
        "capability_type"
    ] == "reasoning"


def test_reflection_adapter_does_not_invent_task_identity():
    adapter = ReflectionToExperienceAdapter()

    with pytest.raises(ValueError):
        adapter.to_experience(
            make_success_reflection(),
            task_id="",
            goal="Some goal",
        )


def test_reflection_adapter_does_not_invent_goal():
    adapter = ReflectionToExperienceAdapter()

    with pytest.raises(ValueError):
        adapter.to_experience(
            make_success_reflection(),
            task_id="task-004",
            goal="",
        )


def test_memory_context_is_preserved():
    adapter = ReflectionToExperienceAdapter()

    experience = adapter.to_experience(
        make_success_reflection(),
        task_id="task-005",
        goal="Use existing memory",
        retrieved_memory_ids=[
            "memory-001",
            "memory-002",
        ],
        selected_artifact_ids=[
            "strategy-001",
        ],
    )

    assert experience.retrieved_memory_ids == (
        "memory-001",
        "memory-002",
    )

    assert experience.selected_artifact_ids == (
        "strategy-001",
    )


def test_adapter_is_deterministic():
    adapter = ReflectionToExperienceAdapter()

    reflection = make_success_reflection()

    first = adapter.to_experience(
        reflection,
        task_id="task-006",
        goal="Deterministic conversion",
    )

    second = adapter.to_experience(
        reflection,
        task_id="task-006",
        goal="Deterministic conversion",
    )

    assert first == second


def test_reflection_record_is_not_mutated():
    adapter = ReflectionToExperienceAdapter()

    reflection = make_success_reflection()

    original = reflection

    adapter.to_experience(
        reflection,
        task_id="task-007",
        goal="No mutation",
    )

    assert reflection == original
