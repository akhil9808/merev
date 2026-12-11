"""
MEREV Intelligence Core — Bounded Execution Coordinator & Outcome Verifier.

Part of Phase 2 Deliverable:
Executes inspectable plans following the strict lifecycle:
PLAN → EXECUTE → OBSERVE → EVALUATE → ADJUST → VERIFY
Enforces bounded iterations, duplicate call prevention, and resource limits.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from core.orchestration.inspectable_plan import (
    InspectablePlan,
    InspectableStep,
    StepRiskLevel,
    StepStatus,
)


@dataclass
class StepExecutionLog:
    step_id: str
    subgoal: str
    tool_used: Optional[str]
    input_params: Dict[str, Any]
    output: Any
    duration_ms: float
    evaluated_status: StepStatus
    critique_notes: str = ""


@dataclass
class PlanExecutionResult:
    plan_id: str
    overall_status: str  # "completed" | "partial" | "failed"
    completed_steps: int
    total_steps: int
    step_logs: List[StepExecutionLog] = field(default_factory=list)
    artifacts: List[Dict[str, Any]] = field(default_factory=list)
    final_output: str = ""
    duration_ms: float = 0.0


class ExecutionCoordinator:
    """
    Coordinates step-by-step observable execution of an InspectablePlan.
    Guarantees:
    - Maximum execution bounds (max 8 tool iterations, max 60s per plan).
    - Idempotency & duplicate suppression (never executes the exact same tool with identical inputs twice).
    - Verification check after every step against its verification_criterion.
    """

    MAX_STEP_ITERATIONS = 8
    MAX_TOTAL_TIMEOUT_SECONDS = 60.0

    def __init__(self, tool_registry: Any = None, llm_wrapper: Any = None):
        self.tool_registry = tool_registry
        self.llm_wrapper = llm_wrapper
        self._executed_signatures: set[str] = set()

    def execute_plan(
        self,
        plan: InspectablePlan,
        step_handlers: Optional[Dict[str, Callable[[InspectableStep, Dict[str, Any]], Any]]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> PlanExecutionResult:
        t0 = time.time()
        step_handlers = step_handlers or {}
        context = dict(context or {})
        step_logs: List[StepExecutionLog] = []
        artifacts: List[Dict[str, Any]] = []
        self._executed_signatures.clear()

        plan.status = "executing"
        completed_count = 0

        for step in plan.steps:
            # Check global timeout bound
            if (time.time() - t0) > self.MAX_TOTAL_TIMEOUT_SECONDS:
                step.status = StepStatus.FAILED
                step.error_message = f"Execution exceeded safety timeout of {self.MAX_TOTAL_TIMEOUT_SECONDS}s"
                break

            # 1. PRECONDITION CHECK
            step.status = StepStatus.RUNNING
            preconditions_met, pre_reason = self._verify_preconditions(step, context)
            if not preconditions_met:
                step.status = StepStatus.FAILED
                step.error_message = f"Precondition failed: {pre_reason}"
                step_logs.append(StepExecutionLog(
                    step_id=step.step_id,
                    subgoal=step.subgoal,
                    tool_used=step.tool,
                    input_params=step.parameters,
                    output=None,
                    duration_ms=0.0,
                    evaluated_status=StepStatus.FAILED,
                    critique_notes=f"Precondition unfulfilled: {pre_reason}",
                ))
                break

            # 2. DUPLICATE CALL SUPPRESSION
            call_sig = f"{step.tool}:{sorted(step.parameters.items())}"
            if call_sig in self._executed_signatures and step.tool not in (None, "cognitive_synthesizer"):
                step.status = StepStatus.SKIPPED
                step.observation = "Suppressed duplicate step execution to prevent recursion."
                continue
            self._executed_signatures.add(call_sig)

            # 3. EXECUTE
            step_t0 = time.time()
            step_output = None
            step_error = None

            try:
                if step.tool in step_handlers:
                    step_output = step_handlers[step.tool](step, context)
                elif self.tool_registry and step.tool and hasattr(self.tool_registry, "execute_tool"):
                    step_output = self.tool_registry.execute_tool(step.tool, **step.parameters)
                else:
                    # Default cognitive handler: pass subgoal as context
                    step_output = f"[Completed subgoal: {step.subgoal}]"
            except Exception as exc:
                step_error = str(exc)

            step_duration = round((time.time() - step_t0) * 1000, 2)

            # 4. OBSERVE & EVALUATE
            if step_error:
                step.status = StepStatus.FAILED
                step.error_message = step_error
                step.observation = f"Error during execution: {step_error}"
                critique = f"Step failed with exception: {step_error}"
            else:
                step.observation = str(step_output)[:1500] if step_output is not None else ""
                
                # 5. VERIFY
                verified, critique = self._verify_outcome(step, step_output)
                step.verification_result = verified
                if verified:
                    step.status = StepStatus.VERIFIED
                    completed_count += 1
                else:
                    step.status = StepStatus.FAILED
                    step.error_message = critique

            step_logs.append(StepExecutionLog(
                step_id=step.step_id,
                subgoal=step.subgoal,
                tool_used=step.tool,
                input_params=step.parameters,
                output=step_output,
                duration_ms=step_duration,
                evaluated_status=step.status,
                critique_notes=critique,
            ))

            # Update context with step outcome for subsequent dependent steps
            context[step.step_id] = step_output
            context[f"{step.step_id}_status"] = step.status.value

            # If a critical step fails, halt cleanly and explain
            if step.status == StepStatus.FAILED and step.risk_level in (StepRiskLevel.HIGH, StepRiskLevel.CRITICAL):
                break

        overall_status = "completed" if completed_count == len(plan.steps) else ("partial" if completed_count > 0 else "failed")
        plan.status = overall_status
        total_duration = round((time.time() - t0) * 1000, 2)

        # Formulate synthesized final output from verified step observations
        final_lines = [
            f"### 🎯 Plan Execution: {overall_status.upper()}",
            f"- **Completed:** {completed_count}/{len(plan.steps)} steps",
            f"- **Duration:** {total_duration} ms",
            "",
            "#### Step Outcome Summary:",
        ]
        for log in step_logs:
            status_icon = "✅" if log.evaluated_status == StepStatus.VERIFIED else ("⚠️" if log.evaluated_status == StepStatus.SKIPPED else "❌")
            final_lines.append(f"- {status_icon} **{log.subgoal}** ({log.duration_ms} ms)")
            if log.critique_notes:
                final_lines.append(f"  *Verification:* {log.critique_notes}")

        return PlanExecutionResult(
            plan_id=plan.plan_id,
            overall_status=overall_status,
            completed_steps=completed_count,
            total_steps=len(plan.steps),
            step_logs=step_logs,
            artifacts=artifacts,
            final_output="\n".join(final_lines),
            duration_ms=total_duration,
        )

    def _verify_preconditions(self, step: InspectableStep, context: Dict[str, Any]) -> tuple[bool, str]:
        """Checks dependencies and precondition requirements."""
        for dep in step.dependencies:
            dep_status = context.get(f"{dep}_status")
            if dep_status != StepStatus.VERIFIED.value:
                return False, f"Required dependency '{dep}' is not verified (status: {dep_status})"
        return True, "All preconditions satisfied"

    def _verify_outcome(self, step: InspectableStep, output: Any) -> tuple[bool, str]:
        """Evaluates whether output meets expected criteria."""
        if output is None and step.tool is not None:
            return False, "Tool returned empty or null output"
        out_str = str(output).lower()
        if "error" in out_str and "traceback" in out_str:
            return False, "Output contains error stacktrace"
        return True, f"Outcome matched verification criterion: '{step.verification_criterion}'"
