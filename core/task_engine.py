"""
Nexora AI OS — TaskEngine (L3)
Handles multi-step "think" intent tasks.

Changes in this version:
  - Phase 4 Milestone 4.1: Governed Adaptive Failure Recovery & Replanning
    - Configurable feature gating: enable_adaptive_replanning (default False)
    - Distinguishes recoverable failures from fatal/prohibited operations
    - Bounded replanning budget: max_replans = 2
    - Loop detection: tracks step failure signatures and plan fingerprints
    - Preserves all completed steps and verified outputs
    - Preserves original task requirements and user constraints
    - Dynamic subplan reformulation via PlanningEngine.reformulate_subplan()
    - Structured recovery outcome recording in completion state and episodic memory
  - Circuit breaker: stops execution after MAX_CONSECUTIVE_FAILURES step failures
  - Skip synthesis: returns single-step result directly (saves 1 LLM call)
  - Failure-aware synthesis: tells LLM which steps failed and why
  - Step result tracking: distinguishes errors from empty results
  - Memory store: guarded, non-blocking (unchanged)

LLM call budget:
  Single-step goal : 1 call (plan) + 0 (no synthesis) = 1 call
  Multi-step goal  : 1 call (plan) + N x agent_loop + 1 (synthesis) = 2+ calls
  Previous worst   : plan + N x synthesis-per-step + final = 8+ calls
"""
import json
from dataclasses import dataclass, field
from time import time, perf_counter
from typing import Any, Mapping, Sequence
from uuid import uuid4

from core.events.schemas import Event, EventType


class CanonicalExecutionContractError(RuntimeError):
    """Raised when AgentLoop violates TaskEngine's canonical execution contract.

    A missing canonical ExecutionResult is an architectural/runtime contract
    violation, not an ordinary step failure. TaskEngine must fail closed rather
    than converting this condition into a recoverable failed step.
    """


from core.llm_wrapper import safe_llm_call
from core.planning.planning_engine import PlanningEngine
from core.planning.planning_event_adapter import PlanningEventAdapter
from core.checkpoint_manager import CheckpointManager
from core.execution.bounded_react import BoundedReActController

class TaskEngineCompletionState(dict):
    """Dictionary subclass supporting both dict indexing and attribute access."""
    def __getattr__(self, name):
        if name in self:
            return self[name]
        if name == "verification":
            from types import SimpleNamespace
            return SimpleNamespace(verified=self.get("verified", False), reason=self.get("reason"))
        if name == "metadata":
            return self
        raise AttributeError(f"'TaskEngineCompletionState' object has no attribute '{name}'")

from core.planning.adaptive_recovery import (
    AdaptiveExecutionPolicy,
    AdaptiveFailureClassifier,
    FailureCategory,
    FailureDiagnosis,
    PlanFingerprintTracker,
    RecoveryOutcomeRecord,
)
from core.planning.experiential_policy import (
    ExperientialPlanningPolicy,
    ExperientialPlanningRecord,
)
from core.verification.postcondition_verifier import PostconditionVerifier
from core.completion import CompletionContract, TaskCompletionIntegrator
from core.kernel.execution.execution_runtime import ExecutionState
from core.observability.metrics import (
    MetricsRegistry,
    create_execution_metrics_registry,
    NEXORA_EXECUTION_LATENCY_METRIC,
)


MAX_CONSECUTIVE_FAILURES = 2   # circuit breaker - matches agent_loop threshold


@dataclass(frozen=True)
class StepExecutionRecord:
    """Canonical structured record for one planned step."""

    step_id: str
    step: str
    original_query: str
    capability: str
    dependencies: tuple[str, ...]
    execution_id: str
    state: str
    success: bool
    output: str
    tool: str | None = None
    metadata: dict = field(default_factory=dict)

    def as_dependency_output(self) -> dict:
        """Return the bounded state exposed to downstream steps."""
        return {
            "step_id": self.step_id,
            "step": self.step,
            "original_query": self.original_query,
            "capability": self.capability,
            "dependencies": list(self.dependencies),
            "execution_id": self.execution_id,
            "state": self.state,
            "success": self.success,
            "output": self.output,
            "tool": self.tool,
            "metadata": dict(self.metadata),
        }


class TaskEngine:
    def __init__(
        self,
        checkpoint_manager=None,
        planning_engine=None,
        event_bus=None,
        metrics_registry=None,
        *,
        enable_adaptive_replanning: bool = False,
        max_replans: int = 2,
        adaptive_policy: AdaptiveExecutionPolicy | None = None,
        enable_experiential_planning: bool = False,
        experiential_policy: ExperientialPlanningPolicy | None = None,
    ):
        self.checkpoints = (
            checkpoint_manager
            if checkpoint_manager is not None
            else CheckpointManager()
        )

        if planning_engine is None:
            raise RuntimeError(
                "Canonical planning_engine is required. "
                "TaskEngine must receive the shared PlanningEngine "
                "from the composition root."
            )

        if not callable(
            getattr(planning_engine, "prepare_plan", None)
        ):
            raise TypeError(
                "planning_engine must expose callable prepare_plan()."
            )

        self.planning_engine = planning_engine
        self.event_bus = event_bus
        self.metrics_registry = (
            metrics_registry
            if metrics_registry is not None
            else create_execution_metrics_registry()
        )
        self.bounded_react = BoundedReActController(max_attempts=2)
        self.postcondition_verifier = PostconditionVerifier()
        self.adaptive_policy = (
            adaptive_policy
            if adaptive_policy is not None
            else AdaptiveExecutionPolicy(enabled=enable_adaptive_replanning)
        )
        self.enable_adaptive_replanning = bool(
            enable_adaptive_replanning or self.adaptive_policy.enabled
        )
        self.experiential_policy = (
            experiential_policy
            if experiential_policy is not None
            else ExperientialPlanningPolicy(enabled=enable_experiential_planning)
        )
        self.enable_experiential_planning = bool(
            enable_experiential_planning or self.experiential_policy.enabled
        )
        self.max_replans = int(max_replans)
        self.completion_state = None

    def _attempt_adaptive_replanning(
        self,
        *,
        user_goal: str,
        current_step_id: str,
        current_step_task: str,
        current_capability: str,
        error_output: str,
        exception: Exception | None = None,
        metadata: Mapping[str, Any] | None = None,
        step_records: list[StepExecutionRecord],
        current_plan_steps: list[Any],
        current_step_idx: int,
        replan_count: int,
        fingerprint_tracker: PlanFingerprintTracker,
        task_id: Any,
        user_constraints: Sequence[str] | None = None,
    ) -> tuple[bool, Any | None, FailureDiagnosis]:
        """
        Attempt governed adaptive subplan reformulation in response to a step failure.

        Returns (replan_success, revised_plan, diagnosis).
        """
        if replan_count >= self.max_replans:
            print(
                f"[TaskEngine] Adaptive replanning budget exhausted "
                f"({replan_count}/{self.max_replans}) - falling back to failure handling"
            )
            return (
                False,
                None,
                FailureDiagnosis(
                    category=FailureCategory.UNKNOWN_FATAL,
                    recoverable=False,
                    reason=f"Replan budget of {self.max_replans} reached",
                ),
            )

        diagnosis = AdaptiveFailureClassifier.diagnose(
            step_task=current_step_task,
            capability=current_capability,
            error_output=error_output,
            exception=exception,
            metadata=metadata,
        )

        print(
            f"[TaskEngine] Adaptive failure diagnosis: "
            f"category={diagnosis.category.value}, "
            f"recoverable={diagnosis.recoverable}, "
            f"strategy={diagnosis.suggested_strategy}, "
            f"reason={diagnosis.reason}"
        )

        if not diagnosis.recoverable:
            print(
                f"[TaskEngine] Non-recoverable failure ({diagnosis.category.value}): "
                "replanning refused to maintain safety and governance."
            )
            return False, None, diagnosis

        # Loop detection: check if this step has failed identically repeatedly
        if fingerprint_tracker.is_step_cycling(
            current_step_task, current_capability, error_output, max_repeats=2
        ):
            print(
                f"[TaskEngine] Step failure cycle detected for task: {current_step_task!r} - "
                "replanning refused to avoid execution loop."
            )
            return False, None, diagnosis

        completed_so_far = [rec for rec in step_records if rec.success]
        remaining_plan_steps = current_plan_steps[current_step_idx + 1:]

        error_context = diagnosis.to_dict()
        error_context["error_output"] = error_output

        failed_step_obj = (
            current_plan_steps[current_step_idx]
            if current_step_idx < len(current_plan_steps)
            else {
                "step_id": current_step_id,
                "task": current_step_task,
                "capability": current_capability,
            }
        )

        try:
            if hasattr(self.planning_engine, "reformulate_subplan"):
                revised_plan = self.planning_engine.reformulate_subplan(
                    goal=user_goal,
                    completed_steps=completed_so_far,
                    failed_step=failed_step_obj,
                    error_context=error_context,
                    remaining_steps=remaining_plan_steps,
                    user_constraints=user_constraints,
                )
            else:
                from core.planning.adaptive_recovery import reformulate_subplan
                revised_plan = reformulate_subplan(
                    self.planning_engine,
                    goal=user_goal,
                    completed_steps=completed_so_far,
                    failed_step=failed_step_obj,
                    error_context=error_context,
                    remaining_steps=remaining_plan_steps,
                    user_constraints=user_constraints,
                )
        except Exception as replan_err:
            print(
                f"[TaskEngine] Subplan reformulation failed or was rejected: {replan_err}"
            )
            return False, None, diagnosis

        # Check plan-level fingerprint to prevent cycle
        is_new_plan, plan_fp = fingerprint_tracker.record_plan(revised_plan.steps)
        if not is_new_plan:
            print(
                f"[TaskEngine] Duplicate plan fingerprint detected ({plan_fp}) - "
                "replanning refused to avoid cycling."
            )
            return False, None, diagnosis

        # Record step failure signature
        fingerprint_tracker.record_step_failure(
            current_step_task, current_capability, error_output
        )

        return True, revised_plan, diagnosis

    def run(
        self,
        user_goal: str,
        agent_loop,
        tool_registry,
        session_id=None,
        task_id=None,
        completion_contract: CompletionContract | None = None,
        completion_state: dict | None = None,
        trace_context: dict | None = None,
        *,
        enable_adaptive_replanning: bool | None = None,
        adaptive_policy: AdaptiveExecutionPolicy | None = None,
        category: str | None = None,
        user_constraints: Sequence[str] | None = None,
        enable_experiential_planning: bool | None = None,
        experiential_policy: ExperientialPlanningPolicy | None = None,
    ) -> str:

        execution_start = perf_counter()

        def record_execution_latency() -> None:
            try:
                self.metrics_registry.record_histogram(
                    NEXORA_EXECUTION_LATENCY_METRIC,
                    (perf_counter() - execution_start) * 1000.0,
                    {"execution_mode": "task_engine"},
                )
            except Exception:
                pass

        if completion_state is None:
            completion_state = {}

        self.completion_state = completion_state

        completion_state["contract_present"] = (
            completion_contract is not None
        )
        completion_state["verified"] = False
        completion_state["evidence_bundle"] = None

        def apply_completion_contract(
            final_output: str,
            execution_succeeded: bool,
        ) -> str:
            if completion_contract is None:
                record_execution_latency()
                return final_output

            result = TaskCompletionIntegrator().evaluate(
                contract=completion_contract,
                execution_succeeded=execution_succeeded,
                task_id=task_id,
            )

            if completion_state is not None:
                completion_state["verified"] = (
                    result.decision.can_complete
                )
                completion_state["reason"] = (
                    result.decision.reason
                )
                completion_state["evidence_bundle"] = result.bundle

            if result.decision.can_complete:
                record_execution_latency()
                return final_output

            return (
                "[TaskEngine] Completion not verified: "
                f"{result.decision.reason}"
            )

        def publish_completion_event(
            final_output: str,
            execution_succeeded: bool,
        ) -> None:
            """Publish the verified completion decision to the canonical EventBus."""

            if completion_contract is None or self.event_bus is None:
                return

            verified = bool(
                completion_state
                and completion_state.get("verified")
            )
            bundle = (
                completion_state.get("evidence_bundle")
                if completion_state is not None
                else None
            )

            try:
                canonical_task_id = PlanningEventAdapter.canonical_task_id(task_id)
                canonical_session_id = PlanningEventAdapter.canonical_session_id(
                    canonical_task_id,
                    session_id,
                )
                event_id = uuid4()
                event_type = (
                    EventType.TASK_COMPLETED
                    if verified
                    else EventType.TASK_FAILED
                )

                payload = {
                    "completion_contract_supplied": True,
                    "execution_succeeded": execution_succeeded,
                    "completion_verified": verified,
                    "completion_outcome": (
                        bundle.final_outcome.value
                        if bundle is not None
                        else ("VERIFIED" if verified else "FAILED")
                    ),
                    "reason": (
                        completion_state.get("reason")
                        if completion_state is not None
                        else None
                    ),
                    "output": final_output,
                }

                if bundle is not None:
                    payload["evidence_bundle"] = {
                        "objective": bundle.objective,
                        "task_id": bundle.task_id,
                        "execution_id": bundle.execution_id,
                        "final_outcome": bundle.final_outcome.value,
                        "verification_results": [
                            {
                                "outcome": item.outcome.value,
                                "verifier": item.verifier,
                                "method": item.method,
                                "reason": item.reason,
                                "evidence_ids": list(item.evidence_ids),
                                "verified_at": item.verified_at,
                            }
                            for item in bundle.verification_results
                        ],
                        "evidence": [
                            {
                                "evidence_id": item.evidence_id,
                                "evidence_type": item.evidence_type,
                                "source": item.source,
                                "value": item.value,
                                "observed_at": item.observed_at,
                                "metadata": dict(item.metadata),
                            }
                            for item in bundle.evidence
                        ],
                    }

                event = Event(
                    event_id=event_id,
                    event_type=event_type,
                    timestamp=time(),
                    task_id=canonical_task_id,
                    session_id=canonical_session_id,
                    producer="core.task_engine.TaskEngine",
                    payload=payload,
                    metadata={
                        "source": "TaskEngine",
                        "completion_contract": True,
                        "completion_verified": verified,
                    },
                    correlation_id=canonical_task_id,
                    causation_id=event_id,
                )

                self.event_bus.publish(event)
            except Exception as event_error:
                print(
                    f"[TaskEngine] Completion event publication failed: {event_error}"
                )

        print("\n[TASK MODE]\n")

        task_id = (
            task_id
            if task_id is not None
            else self.checkpoints.create_task(user_goal)
        )

        if isinstance(trace_context, dict):
            trace_context = dict(trace_context)

            trace_context.setdefault(
                "request_id",
                str(uuid4()),
            )
            trace_context.setdefault(
                "trace_id",
                str(uuid4()),
            )
            trace_context.setdefault(
                "correlation_id",
                str(uuid4()),
            )
            trace_context["task_id"] = str(task_id)
        else:
            trace_context = None

        # STEP 1: Experiential knowledge bridging & canonical planning
        effective_exp_policy = (
            experiential_policy
            if experiential_policy is not None
            else self.experiential_policy
        )

        if enable_experiential_planning is not None:
            active_enable_exp_planning = bool(enable_experiential_planning)
            exp_eligibility_reason = "explicit_override"
        elif effective_exp_policy is not None and effective_exp_policy.enabled:
            is_exp_eligible, exp_eligibility_reason = effective_exp_policy.evaluate_eligibility(
                task_goal=user_goal,
                category=category,
                task_id=str(task_id) if task_id else None,
                metadata=trace_context if isinstance(trace_context, dict) else None,
            )
            active_enable_exp_planning = is_exp_eligible
        else:
            active_enable_exp_planning = bool(self.enable_experiential_planning)
            exp_eligibility_reason = "default_configuration"

        raw_retrieved_lessons = []
        validated_experience_lessons = []

        if active_enable_exp_planning:
            mem_hub = None
            if agent_loop is not None and getattr(agent_loop, "memory_hub", None) is not None:
                mem_hub = agent_loop.memory_hub
            elif hasattr(self, "memory_hub") and getattr(self, "memory_hub", None) is not None:
                mem_hub = self.memory_hub

            if mem_hub is not None:
                try:
                    if hasattr(mem_hub, "recall_records") and callable(mem_hub.recall_records):
                        raw_retrieved_lessons = mem_hub.recall_records(
                            user_goal,
                            min_confidence=effective_exp_policy.min_confidence,
                            limit=effective_exp_policy.max_lessons * 2,
                        )
                    elif hasattr(mem_hub, "_knowledge") and hasattr(mem_hub._knowledge, "recall_records"):
                        raw_retrieved_lessons = mem_hub._knowledge.recall_records(
                            user_goal,
                            min_confidence=effective_exp_policy.min_confidence,
                            limit=effective_exp_policy.max_lessons * 2,
                        )
                except Exception as recall_err:
                    print(f"[TaskEngine] Experiential lesson recall error: {recall_err}")
                    raw_retrieved_lessons = []

            validated_experience_lessons = effective_exp_policy.filter_and_validate_lessons(
                raw_retrieved_lessons,
                user_goal=user_goal,
                user_constraints=user_constraints,
            )
            print(
                f"[TaskEngine] Experiential knowledge bridging: "
                f"{len(raw_retrieved_lessons)} retrieved -> {len(validated_experience_lessons)} approved lessons passed to planner"
            )

        if completion_state is not None:
            completion_state["experiential_planning_enabled"] = active_enable_exp_planning
            completion_state["experiential_eligibility_reason"] = exp_eligibility_reason
            completion_state["lessons_retrieved"] = [dict(l) for l in raw_retrieved_lessons]
            completion_state["lessons_applied"] = [dict(l) for l in validated_experience_lessons]

        try:
            plan, plan_cost = self.planning_engine.prepare_plan(
                user_goal,
                original_query=user_goal,
                experience_lessons=validated_experience_lessons if active_enable_exp_planning else None,
                user_constraints=user_constraints,
            )
        except TypeError:
            # Compatibility with older PlanningEngine signatures.
            try:
                plan, plan_cost = self.planning_engine.prepare_plan(
                    user_goal,
                    original_query=user_goal,
                )
            except TypeError:
                plan, plan_cost = self.planning_engine.prepare_plan(
                    user_goal,
                )
        except Exception as e:
            print(f"[TaskEngine] Canonical planning failed: {e}")
            record_execution_latency()
            return f"[TaskEngine] Planning failed: {e}"

        # Preserve the immutable PlanStep contract long enough to
        # propagate semantic capability metadata into AgentLoop.
        plan_steps = list(plan.steps)

        steps = [
            step.task
            for step in plan_steps
        ]

        if not steps:
            steps = [user_goal]
            plan_steps = []

        print(
            f"[TaskEngine] Canonical Plan "
            f"{plan.plan_id} ({len(steps)} steps)"
        )

        # STEP 2: Execute with circuit breaker & adaptive replanning
        if self.event_bus is not None:
            try:
                plan_event = PlanningEventAdapter.to_event(
                    plan=plan,
                    task_id=task_id,
                    session_id=session_id,
                )
                self.event_bus.publish(
                    plan_event
                )
            except Exception as e:
                print(
                    f"[TaskEngine] PLAN_CREATED publication failed: {e}"
                )

        effective_policy = (
            adaptive_policy
            if adaptive_policy is not None
            else self.adaptive_policy
        )

        if enable_adaptive_replanning is not None:
            active_enable_replanning = bool(enable_adaptive_replanning)
            eligibility_reason = "explicit_override"
        elif effective_policy is not None and effective_policy.enabled:
            is_eligible, eligibility_reason = effective_policy.evaluate_eligibility(
                task_goal=user_goal,
                category=category,
                task_id=str(task_id) if task_id else None,
                metadata=trace_context if isinstance(trace_context, dict) else None,
            )
            active_enable_replanning = is_eligible
        else:
            active_enable_replanning = bool(self.enable_adaptive_replanning)
            eligibility_reason = "default_configuration"

        results = []
        self.step_records = []
        self.dependency_outputs = {}
        step_records = self.step_records
        dependency_outputs = self.dependency_outputs
        consecutive_failures = 0
        replan_count = 0
        recovery_records: list[RecoveryOutcomeRecord] = []
        fingerprint_tracker = PlanFingerprintTracker()

        # Track initial plan fingerprint for loop prevention
        fingerprint_tracker.record_plan(plan_steps if plan_steps else steps)

        current_step_idx = 0

        while current_step_idx < len(steps):
            i = current_step_idx
            step = steps[current_step_idx]
            remaining_steps = steps[current_step_idx + 1:]

            plan_step = (
                plan_steps[current_step_idx]
                if current_step_idx < len(plan_steps)
                else None
            )

            step_id = getattr(
                plan_step,
                "step_id",
                None,
            ) or f"step-{current_step_idx + 1}"

            # RECON: Skip steps that were already executed successfully in earlier replan passes
            if step_id in dependency_outputs and dependency_outputs[step_id].get("success"):
                print(f"[TaskEngine] Step {step_id} already successfully executed - skipping")
                current_step_idx += 1
                continue

            original_query = (
                getattr(
                    plan_step,
                    "original_query",
                    user_goal,
                )
                if plan_step is not None
                else user_goal
            )

            capability = (
                getattr(
                    plan_step,
                    "capability",
                    "general",
                )
                if plan_step is not None
                else "general"
            )

            dependencies = (
                tuple(
                    getattr(
                        plan_step,
                        "dependencies",
                        (),
                    ) or ()
                )
                if plan_step is not None
                else ()
            )

            # Expose ONLY dependency results required by this step.
            current_dependency_outputs = {
                dependency_id: dependency_outputs[dependency_id]
                for dependency_id in dependencies
                if dependency_id in dependency_outputs
            }

            print(
                f"[TaskEngine] Executing step {current_step_idx + 1}/{len(steps)}: {step}"
            )

            print(
                f"[TaskEngine] Step ID: {step_id} "
                f"capability={capability} "
                f"dependencies={dependencies}"
            )

            missing_dependencies = tuple(
                dependency_id
                for dependency_id in dependencies
                if dependency_id not in dependency_outputs
            )

            failed_dependencies = tuple(
                dependency_id
                for dependency_id in dependencies
                if dependency_id in dependency_outputs
                and not bool(
                    dependency_outputs[dependency_id].get(
                        "success",
                        False,
                    )
                )
            )

            if missing_dependencies or failed_dependencies:
                blocked_reasons = []

                if missing_dependencies:
                    blocked_reasons.append(
                        "missing dependencies="
                        f"{missing_dependencies}"
                    )

                if failed_dependencies:
                    blocked_reasons.append(
                        "failed dependencies="
                        f"{failed_dependencies}"
                    )

                blocked_output = (
                    "[Dependency Blocked] "
                    + "; ".join(blocked_reasons)
                )

                if active_enable_replanning:
                    replan_success, revised_plan, diagnosis = self._attempt_adaptive_replanning(
                        user_goal=user_goal,
                        current_step_id=step_id,
                        current_step_task=step,
                        current_capability=capability,
                        error_output=blocked_output,
                        step_records=step_records,
                        current_plan_steps=plan_steps,
                        current_step_idx=current_step_idx,
                        replan_count=replan_count,
                        fingerprint_tracker=fingerprint_tracker,
                        task_id=task_id,
                        user_constraints=user_constraints,
                    )
                    if replan_success and revised_plan is not None:
                        replan_count += 1
                        consecutive_failures = 0
                        rec_record = RecoveryOutcomeRecord(
                            replan_id=revised_plan.plan_id,
                            task_id=str(task_id),
                            replan_number=replan_count,
                            failed_step_id=step_id,
                            failed_step_task=step,
                            failure_category=diagnosis.category.value,
                            failure_reason=diagnosis.reason,
                            recovery_strategy=diagnosis.suggested_strategy or "remedial_subplan",
                            revised_steps=tuple(s.task for s in revised_plan.steps),
                            succeeded=False,
                            final_outcome="in_progress",
                        )
                        recovery_records.append(rec_record)
                        print(
                            f"[TaskEngine] Adaptive replanning #{replan_count} applied: "
                            f"revised plan has {len(revised_plan.steps)} steps."
                        )
                        plan_steps = list(revised_plan.steps)
                        steps = [s.task for s in plan_steps]

                        next_idx = 0
                        for idx, s in enumerate(plan_steps):
                            if not (s.step_id in dependency_outputs and dependency_outputs[s.step_id].get("success")):
                                next_idx = idx
                                break
                        current_step_idx = next_idx
                        continue

                blocked_record = StepExecutionRecord(
                    step_id=step_id,
                    step=step,
                    original_query=original_query,
                    capability=capability,
                    dependencies=dependencies,
                    execution_id=f"{task_id}:{step_id}:blocked",
                    state=ExecutionState.FAILED.value,
                    success=False,
                    output=blocked_output,
                    tool=None,
                    metadata={
                        "dependency_gate": True,
                        "blocked": True,
                        "missing_dependencies": list(
                            missing_dependencies
                        ),
                        "failed_dependencies": list(
                            failed_dependencies
                        ),
                    },
                )

                step_records.append(blocked_record)

                results.append({
                    "step": step,
                    "output": blocked_output,
                    "success": False,
                    "record": blocked_record,
                })

                consecutive_failures += 1

                print(
                    f"[TaskEngine] Step {current_step_idx + 1} BLOCKED: "
                    f"{blocked_output}"
                )

                self.checkpoints.save_step(
                    task_id,
                    failed=step,
                    pending=remaining_steps
                )

                if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                    print(
                        "[TaskEngine] Circuit breaker: "
                        f"{consecutive_failures} consecutive "
                        "failures - stopping"
                    )
                    break

                current_step_idx += 1
                continue

            try:
                agent_loop_kwargs = {
                    "state": None,
                    "from_task_engine": True,
                    "task_id": task_id,
                    "session_id": session_id,
                    "planned_capability": capability,
                    "planned_step_id": step_id,
                    "dependency_outputs": current_dependency_outputs,
                }

                if current_step_idx < len(plan_steps):
                    agent_loop_kwargs[
                        "planned_capability"
                    ] = capability
                    agent_loop_kwargs[
                        "planned_step_id"
                    ] = step_id

                if trace_context is not None:
                    agent_loop_kwargs["trace_context"] = trace_context

                if active_enable_exp_planning and validated_experience_lessons:
                    agent_loop_kwargs["experience_lessons"] = validated_experience_lessons

                def _execute_react_attempt(_context):
                    attempt_output = agent_loop.run(
                        step,
                        tool_registry,
                        **agent_loop_kwargs,
                    )

                    attempt_result = getattr(
                        agent_loop,
                        "last_execution_result",
                        None,
                    )

                    if attempt_result is None:
                        return {
                            "success": False,
                            "retryable": False,
                            "output": attempt_output,
                            "execution_state": None,
                            "execution_id": None,
                        }

                    attempt_postcondition = (
                        self.postcondition_verifier.verify(
                            step,
                            getattr(
                                attempt_result,
                                "output",
                                None,
                            ),
                        )
                    )

                    attempt_success = (
                        attempt_result.state
                        == ExecutionState.COMPLETED
                        and attempt_postcondition.verified
                    )

                    return {
                        "success": attempt_success,
                        "retryable": not attempt_success,
                        "output": attempt_output,
                        "execution_state": attempt_result.state,
                        "execution_id": getattr(
                            attempt_result,
                            "execution_id",
                            None,
                        ),
                    }

                def _should_retry_react(observation):
                    return bool(
                        observation.retryable
                    )

                react_result = self.bounded_react.run(
                    executor=_execute_react_attempt,
                    retry_decider=_should_retry_react,
                    initial_context=dict(agent_loop_kwargs),
                )

                output = react_result.output

                execution_result = getattr(
                    agent_loop,
                    "last_execution_result",
                    None,
                )

                if execution_result is None:
                    raise CanonicalExecutionContractError(
                        "AgentLoop did not publish a canonical "
                        "ExecutionResult for TaskEngine execution."
                    )

                postcondition_result = (
                    self.postcondition_verifier.verify(
                        step,
                        getattr(
                            execution_result,
                            "output",
                            None,
                        ),
                    )
                )

                if not postcondition_result.verified:
                    raise RuntimeError(
                        "Postcondition verification failed for step "
                        f"{current_step_idx + 1}: {postcondition_result.reason}; "
                        f"evidence={postcondition_result.evidence!r}"
                    )

                execution_succeeded = (
                    execution_result.state
                    == ExecutionState.COMPLETED
                )

                score_success = bool(
                    execution_result.metadata.get(
                        "score_success",
                        execution_succeeded,
                    )
                )

                step_failed = not (
                    execution_succeeded
                    and score_success
                )

                if step_failed:
                    if active_enable_replanning:
                        replan_success, revised_plan, diagnosis = self._attempt_adaptive_replanning(
                            user_goal=user_goal,
                            current_step_id=step_id,
                            current_step_task=step,
                            current_capability=capability,
                            error_output=str(output),
                            metadata=execution_result.metadata if execution_result else None,
                            step_records=step_records,
                            current_plan_steps=plan_steps,
                            current_step_idx=current_step_idx,
                            replan_count=replan_count,
                            fingerprint_tracker=fingerprint_tracker,
                            task_id=task_id,
                            user_constraints=user_constraints,
                        )
                        if replan_success and revised_plan is not None:
                            replan_count += 1
                            consecutive_failures = 0
                            rec_record = RecoveryOutcomeRecord(
                                replan_id=revised_plan.plan_id,
                                task_id=str(task_id),
                                replan_number=replan_count,
                                failed_step_id=step_id,
                                failed_step_task=step,
                                failure_category=diagnosis.category.value,
                                failure_reason=diagnosis.reason,
                                recovery_strategy=diagnosis.suggested_strategy or "remedial_subplan",
                                revised_steps=tuple(s.task for s in revised_plan.steps),
                                succeeded=False,
                                final_outcome="in_progress",
                            )
                            recovery_records.append(rec_record)
                            print(
                                f"[TaskEngine] Adaptive replanning #{replan_count} applied: "
                                f"revised plan has {len(revised_plan.steps)} steps."
                            )
                            plan_steps = list(revised_plan.steps)
                            steps = [s.task for s in plan_steps]

                            next_idx = 0
                            for idx, s in enumerate(plan_steps):
                                if not (s.step_id in dependency_outputs and dependency_outputs[s.step_id].get("success")):
                                    next_idx = idx
                                    break
                            current_step_idx = next_idx
                            continue

                    consecutive_failures += 1
                    record = StepExecutionRecord(
                        step_id=step_id,
                        step=step,
                        original_query=original_query,
                        capability=capability,
                        dependencies=dependencies,
                        execution_id=str(
                            execution_result.execution_id
                        ),
                        state=str(
                            execution_result.state.value
                        ),
                        success=False,
                        output=str(output),
                        tool=execution_result.metadata.get(
                            "tool"
                        ),
                        metadata={
                            "score_success": score_success,
                            "score_usefulness": execution_result.metadata.get(
                                "score_usefulness",
                                0.0,
                            ),
                            "score_confidence": execution_result.metadata.get(
                                "score_confidence",
                                0.0,
                            ),
                        },
                    )

                    step_records.append(record)
                    results.append({
                        "step": step,
                        "output": output,
                        "success": False,
                        "record": record,
                    })

                    print(
                        f"[TaskEngine] Step {current_step_idx + 1} failed: {output[:80]}"
                    )
                    self.checkpoints.save_step(
                        task_id,
                        failed=step,
                        pending=remaining_steps
                    )
                    current_step_idx += 1
                else:
                    consecutive_failures = 0
                    record = StepExecutionRecord(
                        step_id=step_id,
                        step=step,
                        original_query=original_query,
                        capability=capability,
                        dependencies=dependencies,
                        execution_id=str(
                            execution_result.execution_id
                        ),
                        state=str(
                            execution_result.state.value
                        ),
                        success=True,
                        output=str(output),
                        tool=execution_result.metadata.get(
                            "tool"
                        ),
                        metadata={
                            "score_success": score_success,
                            "score_usefulness": execution_result.metadata.get(
                                "score_usefulness",
                                0.0,
                            ),
                            "score_confidence": execution_result.metadata.get(
                                "score_confidence",
                                0.0,
                            ),
                        },
                    )

                    step_records.append(record)

                    dependency_outputs[step_id] = (
                        record.as_dependency_output()
                    )

                    results.append({
                        "step": step,
                        "output": output,
                        "success": True,
                        "record": record,
                    })

                    print(
                        f"[TaskEngine] Stored structured result for {step_id}"
                    )

                    self.checkpoints.save_step(
                        task_id,
                        completed=step,
                        pending=remaining_steps
                    )
                    current_step_idx += 1

            except CanonicalExecutionContractError as e:
                print(
                    f"[TaskEngine] Canonical execution contract violation: {e}"
                )
                self.checkpoints.save_step(
                    task_id,
                    failed=step,
                    pending=remaining_steps
                )
                raise

            except Exception as e:
                error_output = f"[Step Error] {str(e)}"
                if active_enable_replanning:
                    replan_success, revised_plan, diagnosis = self._attempt_adaptive_replanning(
                        user_goal=user_goal,
                        current_step_id=step_id,
                        current_step_task=step,
                        current_capability=capability,
                        error_output=error_output,
                        exception=e,
                        step_records=step_records,
                        current_plan_steps=plan_steps,
                        current_step_idx=current_step_idx,
                        replan_count=replan_count,
                        fingerprint_tracker=fingerprint_tracker,
                        task_id=task_id,
                        user_constraints=user_constraints,
                    )
                    if replan_success and revised_plan is not None:
                        replan_count += 1
                        consecutive_failures = 0
                        rec_record = RecoveryOutcomeRecord(
                            replan_id=revised_plan.plan_id,
                            task_id=str(task_id),
                            replan_number=replan_count,
                            failed_step_id=step_id,
                            failed_step_task=step,
                            failure_category=diagnosis.category.value,
                            failure_reason=diagnosis.reason,
                            recovery_strategy=diagnosis.suggested_strategy or "remedial_subplan",
                            revised_steps=tuple(s.task for s in revised_plan.steps),
                            succeeded=False,
                            final_outcome="in_progress",
                        )
                        recovery_records.append(rec_record)
                        print(
                            f"[TaskEngine] Adaptive replanning #{replan_count} applied: "
                            f"revised plan has {len(revised_plan.steps)} steps."
                        )
                        plan_steps = list(revised_plan.steps)
                        steps = [s.task for s in plan_steps]

                        next_idx = 0
                        for idx, s in enumerate(plan_steps):
                            if not (s.step_id in dependency_outputs and dependency_outputs[s.step_id].get("success")):
                                next_idx = idx
                                break
                        current_step_idx = next_idx
                        continue

                consecutive_failures += 1

                fallback_record = StepExecutionRecord(
                    step_id=step_id,
                    step=step,
                    original_query=original_query,
                    capability=capability,
                    dependencies=dependencies,
                    execution_id=f"{task_id}:{step_id}",
                    state=ExecutionState.FAILED.value,
                    success=False,
                    output=error_output,
                    tool=None,
                    metadata={
                        "exception": True,
                    },
                )

                step_records.append(fallback_record)

                results.append({
                    "step": step,
                    "output": error_output,
                    "success": False,
                    "record": fallback_record,
                })

                print(
                    f"[TaskEngine] Step {current_step_idx + 1} exception: {e}"
                )
                self.checkpoints.save_step(
                    task_id,
                    failed=step,
                    pending=remaining_steps
                )
                current_step_idx += 1

            # Circuit breaker
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                print(
                    f"[TaskEngine] Circuit breaker: "
                    f"{consecutive_failures} consecutive failures - stopping"
                )
                break

        # STEP 3: Return or synthesize
        good = [r for r in results if r["success"]]
        bad = [r for r in results if not r["success"]]
        task_overall_success = bool(good and not bad)

        # Update recovery records with final task outcome
        if recovery_records:
            updated_recovery_records = []
            for rec in recovery_records:
                updated_recovery_records.append(
                    RecoveryOutcomeRecord(
                        replan_id=rec.replan_id,
                        task_id=rec.task_id,
                        replan_number=rec.replan_number,
                        failed_step_id=rec.failed_step_id,
                        failed_step_task=rec.failed_step_task,
                        failure_category=rec.failure_category,
                        failure_reason=rec.failure_reason,
                        recovery_strategy=rec.recovery_strategy,
                        revised_steps=rec.revised_steps,
                        succeeded=task_overall_success,
                        final_outcome="COMPLETED" if task_overall_success else "FAILED",
                        timestamp=rec.timestamp,
                    )
                )
            recovery_records = updated_recovery_records

        if completion_state is not None:
            completion_state["status"] = (
                "COMPLETED" if task_overall_success
                else ("CIRCUIT_BREAKER_TRIPPED" if consecutive_failures >= MAX_CONSECUTIVE_FAILURES else "FAILED")
            )
            completion_state["replan_count"] = replan_count
            completion_state["recovery_records"] = [r.to_dict() for r in recovery_records]
            completion_state["recovery_succeeded"] = task_overall_success and (replan_count > 0)
            completion_state["adaptive_replanning_enabled"] = active_enable_replanning
            completion_state["adaptive_eligibility_reason"] = eligibility_reason

        # Observable telemetry emission
        if effective_policy is not None and recovery_records:
            for rec in recovery_records:
                effective_policy.emit_telemetry(rec.to_dict())

        # Learning & MemoryHub integration: attach recovery outcome to episodic memory & history
        if agent_loop is not None and getattr(agent_loop, "memory_hub", None) is not None:
            mem_hub = agent_loop.memory_hub
            if hasattr(mem_hub, "episodic_memory") and isinstance(mem_hub.episodic_memory, list):
                for rec in recovery_records:
                    mem_hub.episodic_memory.append({
                        "type": "adaptive_recovery",
                        "task_id": str(task_id),
                        "goal": user_goal,
                        "replan_number": rec.replan_number,
                        "failed_step": rec.failed_step_task,
                        "failure_category": rec.failure_category,
                        "failure_reason": rec.failure_reason,
                        "recovery_strategy": rec.recovery_strategy,
                        "revised_steps": list(rec.revised_steps),
                        "success": rec.succeeded,
                        "timestamp": rec.timestamp,
                    })
            if hasattr(mem_hub, "store_history") and callable(mem_hub.store_history):
                for rec in recovery_records:
                    mem_hub.store_history(
                        action=f"adaptive_recovery_{rec.failure_category}",
                        context=json.dumps(rec.to_dict(), default=str),
                    )
            if hasattr(mem_hub, "record_behavior") and callable(mem_hub.record_behavior):
                for rec in recovery_records:
                    mem_hub.record_behavior(
                        action="adaptive_replanning_executed",
                        context=f"task={task_id} replan={rec.replan_number} strategy={rec.recovery_strategy} success={rec.succeeded}",
                    )

        # Observable experiential planning evaluation & telemetry
        if active_enable_exp_planning:
            outcome_eval = effective_exp_policy.evaluate_lesson_outcome(
                validated_experience_lessons,
                task_overall_success,
                replan_count,
            )
            if completion_state is not None:
                completion_state["lesson_outcome_evaluation"] = outcome_eval

            exp_record = ExperientialPlanningRecord(
                record_id=f"exp-plan-{uuid4().hex[:12]}",
                task_id=str(task_id),
                goal=user_goal,
                category=category,
                lessons_retrieved_count=len(raw_retrieved_lessons),
                lessons_applied_count=len(validated_experience_lessons),
                lessons_applied_ids=tuple(outcome_eval.get("lesson_ids", [])),
                applied_strategy=plan.metadata.get("applied_strategy"),
                user_constraints=tuple(user_constraints or ()),
                execution_succeeded=task_overall_success,
                replan_count=replan_count,
                outcome_evaluation=outcome_eval.get("outcome", "none"),
            )
            effective_exp_policy.emit_telemetry(exp_record.to_dict())

            if agent_loop is not None and getattr(agent_loop, "memory_hub", None) is not None:
                m_hub = agent_loop.memory_hub
                if hasattr(m_hub, "record_behavior") and callable(m_hub.record_behavior):
                    m_hub.record_behavior(
                        action="experiential_planning_evaluated",
                        context=f"task={task_id} applied={len(validated_experience_lessons)} outcome={outcome_eval.get('outcome')}",
                    )
                if hasattr(m_hub, "store_history") and callable(m_hub.store_history):
                    m_hub.store_history(
                        action="experiential_planning_outcome",
                        context=json.dumps(exp_record.to_dict(), default=str),
                    )

        # Nothing succeeded at all
        if not good:
            error_summary = "; ".join(r["output"][:80] for r in bad)
            final = f"[TaskEngine] All steps failed: {error_summary}"

            final = apply_completion_contract(
                final,
                execution_succeeded=False,
            )

            publish_completion_event(final, False)
            record_execution_latency()

            return final

        # Single successful result - return directly, skip synthesis LLM call
        if len(good) == 1 and not bad:
            final = good[0]["output"]

            final = apply_completion_contract(
                final,
                execution_succeeded=True,
            )

            publish_completion_event(final, True)
            record_execution_latency()

            return final

        # Multiple results or partial failures - synthesize (1 LLM call)
        good_block = "\n".join(
            (
                f"Step ID: {r['record'].step_id}\n"
                f"Step: {r['record'].step}\n"
                f"Capability: {r['record'].capability}\n"
                f"Result: {r['record'].output[:500]}"
            )
            if r.get("record")
            else
            f"Step: {r['step']}\nResult: {r['output'][:500]}"
            for r in good
        )

        failed_block = ""
        if bad:
            failed_block = "\n\nFailed steps (do NOT fabricate results for these):\n"
            failed_block += "\n".join(
                f"- {r['step']}: {r['output'][:100]}"
                for r in bad
            )

        final_prompt = (
            f"User Goal:\n{user_goal}\n\n"
            f"Completed steps:\n{good_block}"
            f"{failed_block}\n\n"
            "Synthesize a clear final answer from the completed steps only.\n"
            "If some steps failed, acknowledge what could not be completed.\n"
            "Do not repeat the step list - give a direct, useful response.\n"
            "Never fabricate results for failed steps."
        )

        try:
            final = safe_llm_call(final_prompt).strip()
        except Exception:
            # Fallback: join good results directly
            final = "\n\n".join(r["output"] for r in good)

        final = apply_completion_contract(
            final,
            execution_succeeded=bool(good) and not bad,
        )

        publish_completion_event(
            final,
            execution_succeeded=bool(good) and not bad,
        )

        # STEP 4: Store to episodic memory (non-blocking)
        memory = getattr(agent_loop, "memory", None)
        if memory is not None:
            try:
                memory.store(
                    f"{user_goal}\n{final}",
                    {"type": "task"}
                )
            except Exception:
                pass

        record_execution_latency()
        return final
