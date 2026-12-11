"""
Closed-Loop Operational Learning Coordinator for Nexora Autonomous Capabilities.

Connects runtime execution outcomes back into the learning and improvement architecture:
Tool Execution → Telemetry & Categorization → PostPromotionOutcomeService →
Episodic Memory → CapabilityGapDetector → EvolutionEngine.

Distinguishes between implementation defects, invalid inputs, infrastructure problems,
and expected diagnostic behaviors to avoid unnecessary or harmful code churn.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Any, Mapping
import uuid

from core.self_improvement.post_promotion_outcome_service import (
    PostPromotionOutcomeService,
)
from core.self_improvement.tool_lifecycle_manager import (
    ToolLifecycleManager,
    ToolLifecycleState,
)


class FailureCategory(str, Enum):
    NONE = "none"
    IMPLEMENTATION_DEFECT = "implementation_defect"
    INVALID_INPUT = "invalid_input"
    INFRASTRUCTURE_PROBLEM = "infrastructure_problem"
    EXPECTED_DIAGNOSTIC = "expected_diagnostic"


@dataclass(frozen=True)
class ExecutionAssessment:
    tool_name: str
    success: bool
    status: str
    duration_seconds: float
    failure_category: FailureCategory
    diagnostic_reason: str
    actionable_for_learning: bool
    lifecycle_state: ToolLifecycleState
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "success": self.success,
            "status": self.status,
            "duration_seconds": self.duration_seconds,
            "failure_category": self.failure_category.value,
            "diagnostic_reason": self.diagnostic_reason,
            "actionable_for_learning": self.actionable_for_learning,
            "lifecycle_state": self.lifecycle_state.value,
            "metadata": dict(self.metadata),
        }


class ClosedLoopLearningCoordinator:
    """
    Coordinates operational telemetry, outcome recording, and closed-loop learning.
    """

    def __init__(
        self,
        lifecycle_manager: ToolLifecycleManager,
        post_promotion_service: PostPromotionOutcomeService | None = None,
        memory_hub: Any = None,
    ) -> None:
        self._lifecycle_manager = lifecycle_manager
        self._post_promotion_service = post_promotion_service
        self._memory_hub = memory_hub

    def classify_failure(
        self,
        input_data: str,
        output_data: Any,
        exception: Exception | None = None,
    ) -> tuple[FailureCategory, str]:
        """Categorize an execution failure to ensure deterministic learning signal."""
        if exception is not None:
            exc_str = str(exception)
            exc_type = type(exception).__name__
            if isinstance(exception, (TimeoutError, PermissionError, OSError)):
                return (
                    FailureCategory.INFRASTRUCTURE_PROBLEM,
                    f"Infrastructure failure: {exc_type} - {exc_str}",
                )
            # Uncaught tool code logic errors
            return (
                FailureCategory.IMPLEMENTATION_DEFECT,
                f"Unhandled tool defect: {exc_type} - {exc_str}",
            )

        out_str = str(output_data)

        if isinstance(output_data, str) and out_str.startswith("[ERROR]"):
            lower = out_str.lower()
            # Distinguish user input complaints vs internal tool defects
            if any(term in lower for term in ("no input", "empty", "invalid parameter", "missing argument", "invalid input")):
                return (
                    FailureCategory.INVALID_INPUT,
                    f"Invalid client input handled gracefully: {out_str[:120]}",
                )
            if any(term in lower for term in ("unsupported format", "cannot process")):
                return (
                    FailureCategory.EXPECTED_DIAGNOSTIC,
                    f"Expected domain diagnostic: {out_str[:120]}",
                )
            return (
                FailureCategory.IMPLEMENTATION_DEFECT,
                f"Tool returned error indicator: {out_str[:120]}",
            )

        if isinstance(output_data, dict) and output_data.get("status") == "error":
            return (
                FailureCategory.IMPLEMENTATION_DEFECT,
                f"Structured error response: {output_data.get('data', '')[:120]}",
            )

        return FailureCategory.NONE, ""

    def process_execution(
        self,
        tool_name: str,
        input_data: str,
        output_data: Any,
        duration_seconds: float,
        exception: Exception | None = None,
        candidate_id: str | None = None,
        proposal_id: str | None = None,
        verification_id: str = "canary-safety-v2",
        provenance: dict[str, Any] | None = None,
    ) -> ExecutionAssessment:
        """
        Ingest one live execution event, update lifecycle health, record post-promotion
        outcomes, and store episodic evidence.
        """
        clean_name = tool_name.lower().strip()
        is_success = (exception is None)

        if is_success:
            if isinstance(output_data, str) and output_data.startswith("[ERROR]"):
                is_success = False
            elif isinstance(output_data, dict) and output_data.get("status") == "error":
                is_success = False

        if is_success:
            category = FailureCategory.NONE
            reason = "Execution completed successfully"
            actionable = False
            status = "success"
        else:
            category, reason = self.classify_failure(input_data, output_data, exception)
            # Only genuine implementation defects are actionable for self-improvement
            actionable = (category == FailureCategory.IMPLEMENTATION_DEFECT)
            status = "failure"

        # 1. Update lifecycle telemetry and monitoring
        current_state = self._lifecycle_manager.record_execution(
            clean_name,
            success=is_success,
            latency_seconds=duration_seconds,
            error_message=reason if not is_success else "",
        )

        # 2. Record in PostPromotionOutcomeService if candidate & proposal IDs are known
        if self._post_promotion_service and candidate_id and proposal_id:
            try:
                self._post_promotion_service.record_outcome(
                    candidate_id=candidate_id,
                    proposal_id=proposal_id,
                    status=status,
                    goal_satisfied=is_success,
                    summary=f"Tool execution for '{clean_name}': {reason}",
                    verification_id=verification_id,
                    target_file=f"tools/generated_tools/{clean_name}.py",
                    promotion_provenance=provenance,
                    failure_reason=reason if not is_success else None,
                )
            except Exception as e:
                print(f"[ClosedLoopLearningCoordinator] Failed recording post-promotion outcome: {e}")

        # 3. Record in Episodic Memory in MemoryHub
        if self._memory_hub:
            if not hasattr(self._memory_hub, "episodic_memory"):
                self._memory_hub.episodic_memory = []
            trace_entry = {
                "trace_id": f"trace-{uuid.uuid4().hex[:8]}",
                "tool_name": clean_name,
                "task": f"Execute tool {clean_name}",
                "input_sample": str(input_data)[:200],
                "status": status,
                "success": is_success,
                "error": reason if not is_success else "",
                "error_message": reason if not is_success else "",
                "duration_seconds": duration_seconds,
                "failure_category": category.value,
                "reason": reason,
                "actionable": actionable,
                "timestamp": time.time(),
            }
            if isinstance(self._memory_hub.episodic_memory, list):
                self._memory_hub.episodic_memory.append(trace_entry)
            if hasattr(self._memory_hub, "store_history"):
                try:
                    self._memory_hub.store_history(f"tool_execution:{clean_name}", str(trace_entry))
                except Exception:
                    pass

        return ExecutionAssessment(
            tool_name=clean_name,
            success=is_success,
            status=status,
            duration_seconds=duration_seconds,
            failure_category=category,
            diagnostic_reason=reason,
            actionable_for_learning=actionable,
            lifecycle_state=current_state,
            metadata={
                "candidate_id": candidate_id,
                "proposal_id": proposal_id,
                "timestamp": time.time(),
            },
        )
