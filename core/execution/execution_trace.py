"""
Canonical ExecutionTrace contract for IMP-008 and SPEC-020 §11.7.

This module defines the immutable canonical execution trace passed to
ReflectionEngine.evaluate_trace() for post-execution evaluation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Tuple


@dataclass(frozen=True)
class ExecutionTrace:
    """
    Immutable canonical execution trace for reflection evaluation.

    Constructed by AgentLoop at the end of task execution and passed
    to ReflectionEngine.evaluate_trace() for quality scoring, failure
    analysis, and reflection record generation.

    All fields preserve AgentLoop trace semantics as of NAOA-NEXT-18H.
    """

    # ---------------------------------------------------------
    # IDENTITY
    # ---------------------------------------------------------

    trace_id: str
    """
    Unique identifier for this execution trace.

    Format: task_id string if available, otherwise "live_execution"
    for interactive non-task executions.
    """

    # ---------------------------------------------------------
    # EXECUTION OUTCOME
    # ---------------------------------------------------------

    success: bool
    """
    Whether all execution steps completed successfully.

    True if all steps succeeded, False if any step failed or was
    skipped due to circuit breaker activation.
    """

    goal_satisfied: bool
    """
    Whether the execution produced useful results.

    True if at least one step returned a successful result,
    False if no useful output was produced.
    """

    # ---------------------------------------------------------
    # QUALITY SIGNALS
    # ---------------------------------------------------------

    confidence_verified: bool
    """
    Whether execution confidence meets minimum threshold.

    True if minimum step confidence >= 0.5, False otherwise.
    """

    confidence: float = 0.0
    """
    Average confidence score across all execution steps.

    Range: 0.0-1.0. Computed as mean of step confidence values.
    Defaults to 0.0 if no steps executed.
    """

    usefulness: float = 0.0
    """
    Average usefulness score across all execution steps.

    Range: 0.0-1.0. Computed as mean of step usefulness values.
    Defaults to 0.0 if no steps executed.
    """

    # ---------------------------------------------------------
    # OBSERVATIONS
    # ---------------------------------------------------------

    observations: Tuple[str, ...] = field(default_factory=tuple)
    """
    Human-readable step execution observations.

    Contains reason strings from StepScore results explaining why
    each step succeeded, failed, or was scored as it was.
    """

    # ---------------------------------------------------------
    # FAILURE METADATA
    # ---------------------------------------------------------

    error_code: str | None = None
    """
    Canonical error code if execution failed.

    Set to "EXECUTION_FAILURE" when success=False.
    Used by ReflectionEngine.analyze_failure() to attribute
    failures to pipeline stages (reasoning, planning, discovery,
    execution).
    """

    # ---------------------------------------------------------
    # CAPABILITY METADATA (optional)
    # ---------------------------------------------------------

    capability_type: str | None = None
    """
    Optional capability type used during execution.

    Set when execution invoked a specific capability (e.g. "research",
    "analysis", "summary"). Used by LearningEngine to update
    capability-specific performance ratings.
    """

    tool_id: str | None = None
    """
    Optional tool identifier used during execution.

    Set when execution invoked a specific tool. Used by LearningEngine
    to update tool-specific performance ratings.
    """

    def __post_init__(self):
        """Validate required fields at construction time."""

        if not self.trace_id or not self.trace_id.strip():
            raise ValueError(
                "ExecutionTrace.trace_id must not be empty"
            )

        if not isinstance(self.success, bool):
            raise TypeError(
                "ExecutionTrace.success must be bool"
            )

        if not isinstance(self.goal_satisfied, bool):
            raise TypeError(
                "ExecutionTrace.goal_satisfied must be bool"
            )

        if not isinstance(self.confidence_verified, bool):
            raise TypeError(
                "ExecutionTrace.confidence_verified must be bool"
            )

        if not isinstance(self.confidence, (int, float)):
            raise TypeError(
                "ExecutionTrace.confidence must be numeric"
            )

        if not isinstance(self.usefulness, (int, float)):
            raise TypeError(
                "ExecutionTrace.usefulness must be numeric"
            )

        if not isinstance(self.observations, tuple):
            raise TypeError(
                "ExecutionTrace.observations must be tuple"
            )
