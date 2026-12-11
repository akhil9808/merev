"""
Unit tests for canonical ExecutionTrace contract (IMP-008, SPEC-020 §11.7).

Verifies:
- Immutability enforcement
- Required field validation
- Compatibility with ReflectionEngine.evaluate_trace()
- AgentLoop trace semantics preservation
"""

from dataclasses import FrozenInstanceError

import pytest

from core.execution.execution_trace import ExecutionTrace
from core.reflection.reflection_engine import (
    ReflectionEngine,
    ReflectionRecord,
)


def test_execution_trace_is_immutable():
    """Verify ExecutionTrace frozen dataclass cannot be mutated."""

    trace = ExecutionTrace(
        trace_id="test-trace-001",
        success=True,
        goal_satisfied=True,
        confidence_verified=True,
        confidence=0.9,
        usefulness=0.95,
        observations=("Step 1 completed successfully.",),
    )

    with pytest.raises(FrozenInstanceError):
        trace.success = False

    with pytest.raises(FrozenInstanceError):
        trace.confidence = 0.5


def test_execution_trace_requires_trace_id():
    """Verify trace_id must be non-empty."""

    with pytest.raises(ValueError, match="trace_id must not be empty"):
        ExecutionTrace(
            trace_id="",
            success=True,
            goal_satisfied=True,
            confidence_verified=True,
        )

    with pytest.raises(ValueError, match="trace_id must not be empty"):
        ExecutionTrace(
            trace_id="   ",
            success=True,
            goal_satisfied=True,
            confidence_verified=True,
        )


def test_execution_trace_requires_bool_fields():
    """Verify success, goal_satisfied, confidence_verified are bool."""

    with pytest.raises(TypeError, match="success must be bool"):
        ExecutionTrace(
            trace_id="test-001",
            success="true",  # string not bool
            goal_satisfied=True,
            confidence_verified=True,
        )

    with pytest.raises(TypeError, match="goal_satisfied must be bool"):
        ExecutionTrace(
            trace_id="test-001",
            success=True,
            goal_satisfied=1,  # int not bool
            confidence_verified=True,
        )


def test_execution_trace_requires_numeric_scores():
    """Verify confidence and usefulness are numeric."""

    with pytest.raises(TypeError, match="confidence must be numeric"):
        ExecutionTrace(
            trace_id="test-001",
            success=True,
            goal_satisfied=True,
            confidence_verified=True,
            confidence="0.9",  # string not numeric
        )

    with pytest.raises(TypeError, match="usefulness must be numeric"):
        ExecutionTrace(
            trace_id="test-001",
            success=True,
            goal_satisfied=True,
            confidence_verified=True,
            usefulness=None,
        )


def test_execution_trace_requires_tuple_observations():
    """Verify observations must be tuple."""

    with pytest.raises(TypeError, match="observations must be tuple"):
        ExecutionTrace(
            trace_id="test-001",
            success=True,
            goal_satisfied=True,
            confidence_verified=True,
            observations=["observation 1"],  # list not tuple
        )


def test_execution_trace_successful_execution():
    """Verify successful execution trace construction."""

    trace = ExecutionTrace(
        trace_id="task-12345",
        success=True,
        goal_satisfied=True,
        confidence_verified=True,
        confidence=0.92,
        usefulness=0.88,
        observations=(
            "Step 1: Research completed",
            "Step 2: Analysis completed",
        ),
    )

    assert trace.trace_id == "task-12345"
    assert trace.success is True
    assert trace.goal_satisfied is True
    assert trace.confidence_verified is True
    assert trace.confidence == 0.92
    assert trace.usefulness == 0.88
    assert trace.error_code is None
    assert len(trace.observations) == 2


def test_execution_trace_failed_execution():
    """Verify failed execution trace with error_code."""

    trace = ExecutionTrace(
        trace_id="task-67890",
        success=False,
        goal_satisfied=False,
        confidence_verified=False,
        confidence=0.2,
        usefulness=0.1,
        observations=("Step 1 failed: tool not found",),
        error_code="EXECUTION_FAILURE",
    )

    assert trace.success is False
    assert trace.error_code == "EXECUTION_FAILURE"
    assert trace.goal_satisfied is False


def test_execution_trace_default_values():
    """Verify optional fields have correct defaults."""

    trace = ExecutionTrace(
        trace_id="test-minimal",
        success=True,
        goal_satisfied=True,
        confidence_verified=True,
    )

    assert trace.confidence == 0.0
    assert trace.usefulness == 0.0
    assert trace.observations == ()
    assert trace.error_code is None
    assert trace.capability_type is None
    assert trace.tool_id is None


def test_execution_trace_with_capability_metadata():
    """Verify capability_type and tool_id metadata fields."""

    trace = ExecutionTrace(
        trace_id="test-capability",
        success=True,
        goal_satisfied=True,
        confidence_verified=True,
        capability_type="research",
        tool_id="web_search",
    )

    assert trace.capability_type == "research"
    assert trace.tool_id == "web_search"


def test_execution_trace_reflection_engine_compatibility():
    """
    Verify ExecutionTrace is compatible with ReflectionEngine.evaluate_trace().

    This is the critical integration test proving ExecutionTrace can be
    passed to the existing ReflectionEngine without breaking compatibility.
    """

    engine = ReflectionEngine()

    trace = ExecutionTrace(
        trace_id="reflection-compat-test",
        success=True,
        goal_satisfied=True,
        confidence_verified=True,
        confidence=0.85,
        usefulness=0.90,
        observations=(
            "Execution completed successfully",
            "All steps returned results",
        ),
    )

    # This must not raise - ReflectionEngine accepts duck-typed objects
    record = engine.evaluate_trace(trace)

    assert isinstance(record, ReflectionRecord)
    assert record.trace_id == "reflection-compat-test"
    assert record.goal_satisfied is True
    assert record.confidence_verified is True
    assert record.failure_analysis is None
    assert len(record.observations) == 2


def test_execution_trace_reflection_engine_failure_compatibility():
    """Verify failed ExecutionTrace triggers ReflectionEngine failure analysis."""

    engine = ReflectionEngine()

    trace = ExecutionTrace(
        trace_id="reflection-failure-test",
        success=False,
        goal_satisfied=False,
        confidence_verified=False,
        confidence=0.1,
        usefulness=0.0,
        observations=("Tool execution failed",),
        error_code="EXECUTION_FAILURE",
    )

    record = engine.evaluate_trace(trace)

    assert isinstance(record, ReflectionRecord)
    assert record.trace_id == "reflection-failure-test"
    assert record.failure_analysis is not None
    assert record.goal_satisfied is False


def test_execution_trace_preserves_agentloop_semantics():
    """
    Verify ExecutionTrace preserves all AgentLoop trace dictionary fields.

    This test documents the contract between AgentLoop trace construction
    and ExecutionTrace to ensure no semantic drift during migration.
    """

    # Simulate AgentLoop trace dictionary structure (agent_loop.py:1925-1960)
    agentloop_trace_dict = {
        "trace_id": "task-999",
        "success": True,
        "goal_satisfied": True,
        "confidence_verified": True,
        "confidence": 0.88,
        "usefulness": 0.92,
        "observations": (
            "Step executed successfully",
        ),
    }

    # Convert to ExecutionTrace
    trace = ExecutionTrace(**agentloop_trace_dict)

    # Verify all fields preserved
    assert trace.trace_id == agentloop_trace_dict["trace_id"]
    assert trace.success == agentloop_trace_dict["success"]
    assert trace.goal_satisfied == agentloop_trace_dict["goal_satisfied"]
    assert trace.confidence_verified == agentloop_trace_dict["confidence_verified"]
    assert trace.confidence == agentloop_trace_dict["confidence"]
    assert trace.usefulness == agentloop_trace_dict["usefulness"]
    assert trace.observations == agentloop_trace_dict["observations"]


def test_execution_trace_dict_compatibility_via_reflection():
    """
    Verify ReflectionEngine still accepts dictionary traces (backward compat).

    This ensures ExecutionTrace introduction does not break existing code
    that passes dictionary traces to evaluate_trace().
    """

    engine = ReflectionEngine()

    # Dictionary trace (legacy format)
    dict_trace = {
        "trace_id": "dict-trace-001",
        "success": True,
        "goal_satisfied": True,
        "confidence_verified": True,
        "confidence": 0.75,
        "usefulness": 0.80,
        "observations": ("Legacy dict trace",),
    }

    # ReflectionEngine must still accept dictionaries
    record = engine.evaluate_trace(dict_trace)

    assert isinstance(record, ReflectionRecord)
    assert record.trace_id == "dict-trace-001"
    assert record.goal_satisfied is True
