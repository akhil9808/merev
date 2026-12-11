"""
Nexora Canonical Objective Evaluator.

Evaluates whether execution outcomes satisfy the original objective,
respect user constraints, and meet completeness requirements.

Invariants:
- Deterministic and provider-agnostic.
- Does not modify runtime state, persist memory, or approve knowledge.
- Preserves governance: user constraints strictly supersede execution heuristics.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class ObjectiveEvaluationResult:
    """
    Immutable canonical result of evaluating execution outcomes against
    the original user objective and constraints.
    """

    goal: str
    satisfied: bool
    completeness_score: float  # 0.0 to 1.0
    successful_steps: int
    total_steps: int
    missing_requirements: tuple[str, ...] = ()
    contradictions_detected: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    planning_quality: float = 1.0
    execution_reliability: float = 1.0
    replanning_effectiveness: float = 1.0
    adaptation_effectiveness: float = 1.0
    unnecessary_actions_count: int = 0
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.goal).strip():
            raise ValueError("ObjectiveEvaluationResult.goal must not be empty.")

        if not 0.0 <= float(self.completeness_score) <= 1.0:
            raise ValueError("completeness_score must be between 0.0 and 1.0.")

        if self.successful_steps < 0:
            raise ValueError("successful_steps must be >= 0.")

        if self.total_steps < 0:
            raise ValueError("total_steps must be >= 0.")

        if self.successful_steps > self.total_steps and self.total_steps > 0:
            raise ValueError("successful_steps cannot exceed total_steps.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CognitiveBaselineMetrics:
    """
    Empirical operational metrics established across historical execution records.
    """

    total_executions: int
    objective_completion_rate: float
    average_completeness_score: float
    constraint_violation_rate: float
    execution_success_rate: float
    replan_frequency: float
    adaptation_effectiveness: float
    planning_efficiency: float
    has_sufficient_data: bool
    data_limitation_notice: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CognitiveBaselineEvaluator:
    """
    Evaluates aggregate operational execution baselines across recorded history.
    Detects whether sufficient data exists (minimum 3 executions) before asserting trends.
    """

    MIN_SAMPLE_SIZE = 3

    @classmethod
    def evaluate_history(
        cls,
        execution_records: Sequence[Mapping[str, Any]],
    ) -> CognitiveBaselineMetrics:
        records = list(execution_records or [])
        total = len(records)
        if total < cls.MIN_SAMPLE_SIZE:
            return CognitiveBaselineMetrics(
                total_executions=total,
                objective_completion_rate=0.0,
                average_completeness_score=0.0,
                constraint_violation_rate=0.0,
                execution_success_rate=0.0,
                replan_frequency=0.0,
                adaptation_effectiveness=1.0,
                planning_efficiency=1.0,
                has_sufficient_data=False,
                data_limitation_notice=(
                    f"Insufficient execution history (n={total} < {cls.MIN_SAMPLE_SIZE}); "
                    "baseline cannot be reliably established without comparative empirical data."
                ),
            )

        satisfied_count = 0
        total_completeness = 0.0
        violation_count = 0
        success_count = 0
        replan_count = 0
        adaptation_attempts = 0
        adaptation_successes = 0

        for r in records:
            if bool(r.get("objective_satisfied") or r.get("goal_satisfied")):
                satisfied_count += 1
            total_completeness += float(r.get("completeness_score", 1.0 if r.get("success") else 0.0))
            if bool(r.get("contradictions_detected") or r.get("constraint_violation")):
                violation_count += 1
            if bool(r.get("success") or r.get("status") == "success"):
                success_count += 1
            if bool(r.get("replan_occurred") or r.get("replan_count", 0) > 0):
                replan_count += 1
            if bool(r.get("adaptation_applied")):
                adaptation_attempts += 1
                if bool(r.get("adaptation_success")):
                    adaptation_successes += 1

        adapt_eff = (
            (adaptation_successes / adaptation_attempts)
            if adaptation_attempts > 0
            else 1.0
        )

        return CognitiveBaselineMetrics(
            total_executions=total,
            objective_completion_rate=round(satisfied_count / total, 4),
            average_completeness_score=round(total_completeness / total, 4),
            constraint_violation_rate=round(violation_count / total, 4),
            execution_success_rate=round(success_count / total, 4),
            replan_frequency=round(replan_count / total, 4),
            adaptation_effectiveness=round(adapt_eff, 4),
            planning_efficiency=round(total_completeness / total, 4),
            has_sufficient_data=True,
            data_limitation_notice=None,
        )


class ObjectiveEvaluator:
    """
    Evaluator that assesses whether execution outputs satisfy the original objective.

    Distinguishes substantive successful results from vacuous success (e.g. error
    messages returned with status 0 or empty responses).
    """

    evaluator_name = "canonical_objective_evaluator"

    _FAILURE_PATTERNS = [
        re.compile(r"\b(error|failed|failure|exception|traceback)\b", re.IGNORECASE),
        re.compile(r"\b(not found|no such file|unable to locate|cannot find)\b", re.IGNORECASE),
        re.compile(r"\b(permission denied|unauthorized|forbidden)\b", re.IGNORECASE),
        re.compile(r"\b(connection refused|timed out|unreachable)\b", re.IGNORECASE),
    ]

    _SUBSTANTIVE_MIN_CHARS = 3

    def evaluate(
        self,
        goal: str,
        step_results: Sequence[Mapping[str, Any]],
        *,
        user_constraints: Sequence[str] | None = None,
        replan_count: int = 0,
        replan_strategy: Any = None,
    ) -> ObjectiveEvaluationResult:
        normalized_goal = str(goal or "").strip()
        if not normalized_goal:
            raise ValueError("goal must not be empty.")

        constraints = list(user_constraints or [])
        reasons = []
        missing_requirements = []
        contradictions = []

        if not step_results:
            return ObjectiveEvaluationResult(
                goal=normalized_goal,
                satisfied=False,
                completeness_score=0.0,
                successful_steps=0,
                total_steps=0,
                missing_requirements=("No execution results available",),
                reasons=("Execution produced no step results",),
                planning_quality=0.0,
                execution_reliability=0.0,
                replanning_effectiveness=0.0 if replan_count > 0 else 1.0,
                adaptation_effectiveness=1.0,
                unnecessary_actions_count=0,
            )

        total_steps = len(step_results)
        successful_steps = 0
        vacuous_or_error_steps = 0
        adaptation_applied_count = 0
        adaptation_success_count = 0

        # Check user constraint violations and step outcomes
        for idx, result in enumerate(step_results, start=1):
            tool = str(result.get("tool") or "").strip().lower()
            status = str(result.get("status") or "").strip().lower()
            output = str(result.get("output") or "").strip()
            score = result.get("score")

            is_score_success = bool(getattr(score, "success", False) if score else (status == "success"))
            usefulness = float(getattr(score, "usefulness", 0.0) if score else (1.0 if is_score_success else 0.0))

            # Track adaptation metrics
            adaptation_data = result.get("adaptation_metadata") if isinstance(result, dict) else {}
            if (adaptation_data and adaptation_data.get("applied")) or result.get("adaptation_applied"):
                adaptation_applied_count += 1
                if is_score_success and (adaptation_data.get("adaptation_success", False) or result.get("adaptation_success")):
                    adaptation_success_count += 1

            # Check for negative constraint violations
            for constraint in constraints:
                lower_constraint = constraint.lower()
                if "no file write" in lower_constraint or "read only" in lower_constraint or "do not write" in lower_constraint:
                    if "write" in tool or "create" in tool:
                        contradictions.append(f"Step {idx} executed file write tool {tool} violating constraint: {constraint}")
                if "no web search" in lower_constraint or "offline" in lower_constraint:
                    if "search" in tool or "web" in tool:
                        contradictions.append(f"Step {idx} executed search tool {tool} violating constraint: {constraint}")

            # Check if output contains explicit failure indicators
            has_error_pattern = False
            for pat in self._FAILURE_PATTERNS:
                if pat.search(output) and not is_score_success:
                    has_error_pattern = True
                    break

            is_substantive = len(output) >= self._SUBSTANTIVE_MIN_CHARS and not has_error_pattern

            if is_score_success and is_substantive and usefulness >= 0.3:
                successful_steps += 1
            else:
                vacuous_or_error_steps += 1
                step_name = str(result.get("step") or f"step-{idx}")
                reasons.append(f"Step {idx} ({step_name}) did not produce substantive successful outcome")

        # Missing requirement assessment
        lower_goal = normalized_goal.lower()
        if "summarize" in lower_goal or "summary" in lower_goal:
            # Check if any step produced summary content
            has_summary_output = any(
                "summary" in str(r.get("tool", "")).lower()
                or len(str(r.get("output", ""))) > 20
                for r in step_results
                if bool(getattr(r.get("score"), "success", False) or r.get("status") == "success")
            )
            if not has_summary_output:
                missing_requirements.append("Summarization output was requested but not produced")

        if contradictions:
            reasons.extend(contradictions)

        # Completeness calculation
        raw_ratio = successful_steps / total_steps if total_steps > 0 else 0.0
        constraint_penalty = 0.5 if contradictions else 0.0
        missing_penalty = 0.25 * len(missing_requirements)

        completeness_score = max(0.0, min(1.0, raw_ratio - constraint_penalty - missing_penalty))
        satisfied = bool(
            successful_steps == total_steps
            and not contradictions
            and not missing_requirements
            and completeness_score >= 0.75
        )

        if satisfied:
            reasons.append("All planned steps completed with substantive outcomes satisfying the objective")

        planning_quality = round(successful_steps / total_steps, 4) if total_steps > 0 else 0.0
        execution_reliability = round((total_steps - vacuous_or_error_steps) / total_steps, 4) if total_steps > 0 else 0.0

        if replan_count > 0:
            replanning_effectiveness = 1.0 if satisfied else 0.0
        else:
            replanning_effectiveness = 1.0

        if adaptation_applied_count > 0:
            adaptation_effectiveness = round(adaptation_success_count / adaptation_applied_count, 4)
        else:
            adaptation_effectiveness = 1.0

        return ObjectiveEvaluationResult(
            goal=normalized_goal,
            satisfied=satisfied,
            completeness_score=round(completeness_score, 4),
            successful_steps=successful_steps,
            total_steps=total_steps,
            missing_requirements=tuple(missing_requirements),
            contradictions_detected=tuple(contradictions),
            reasons=tuple(reasons),
            planning_quality=planning_quality,
            execution_reliability=execution_reliability,
            replanning_effectiveness=replanning_effectiveness,
            adaptation_effectiveness=adaptation_effectiveness,
            unnecessary_actions_count=vacuous_or_error_steps,
            metadata={
                "vacuous_or_error_steps": vacuous_or_error_steps,
                "user_constraints_evaluated": len(constraints),
                "replan_count": replan_count,
                "evaluator": self.evaluator_name,
            },
        )
