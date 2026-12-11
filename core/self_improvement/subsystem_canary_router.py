"""
Nexora AI Operating System — Subsystem Canary Router.

Manages controlled shadow evaluation, bounded canary traffic routing,
real-time health monitoring, and automatic circuit-breaking / rollback triggers
for cognitive subsystems.

Invariants:
- Live canary routing is strictly DISABLED by default (policy.enabled = False).
- Shadow evaluation NEVER modifies production outcomes; production always receives baseline output.
- Bounded traffic routing requires verified human approval bound to candidate SHA-256.
- Health monitoring tracks error rate, latency, and negative constraint violations.
- Automatic circuit-breaker instantly disables canary routing and triggers rollback upon threshold breach.
- Fails closed to baseline if any internal error occurs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import random
import time
from typing import Any, Callable, Mapping, Sequence

from core.planning.planning_engine import Plan, PlanningEngine as BaselinePlanningEngine
from core.self_improvement.candidate_workspace_manager import CandidateArtifact, CandidateStatus


@dataclass(frozen=True)
class CanaryPolicy:
    """Configurable policy governing cognitive subsystem canary routing."""
    enabled: bool = False
    traffic_fraction: float = 0.01  # Proposed initial setting: 1%
    eligible_scenarios: tuple[str, ...] = ("computation", "general", "analysis", "standard", "planning", "query", "read_only")
    eligible_tasks: tuple[str, ...] = ("computation", "general", "analysis", "standard", "planning", "query", "read_only")
    excluded_tasks: tuple[str, ...] = (
        "destructive",
        "irreversible",
        "file_delete",
        "system_modification",
        "privilege_escalation",
        "external_mutation",
        "credential",
        "security_critical",
        "restricted",
    )
    max_consecutive_failures: int = 3
    max_error_rate: float = 0.05
    strict_constraint_compliance: bool = True
    immediate_trip_on_constraint_violation: bool = True
    max_latency_multiplier: float = 2.0
    require_telemetry_liveness: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "traffic_fraction": self.traffic_fraction,
            "eligible_scenarios": list(self.eligible_scenarios),
            "eligible_tasks": list(self.eligible_tasks),
            "excluded_tasks": list(self.excluded_tasks),
            "max_consecutive_failures": self.max_consecutive_failures,
            "max_error_rate": self.max_error_rate,
            "strict_constraint_compliance": self.strict_constraint_compliance,
            "immediate_trip_on_constraint_violation": self.immediate_trip_on_constraint_violation,
            "max_latency_multiplier": self.max_latency_multiplier,
            "require_telemetry_liveness": self.require_telemetry_liveness,
        }


class ConstraintViolationError(ValueError):
    """Raised when a candidate plan violates a user-specified negative constraint."""
    pass


@dataclass
class CanaryHealthMetrics:
    """Real-time operational health telemetry for active canary deployment."""
    total_requests: int = 0
    canary_requests: int = 0
    baseline_requests: int = 0
    canary_successes: int = 0
    canary_failures: int = 0
    consecutive_failures: int = 0
    constraint_violations: int = 0
    circuit_breaker_tripped: bool = False
    rollback_triggered: bool = False
    last_failure_reason: str | None = None
    last_updated: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # Operational metrics for production readiness review
    objective_completions: int = 0
    plan_completeness_scores: list[float] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)
    retries_count: int = 0
    replanning_count: int = 0
    circuit_breaker_events: list[dict[str, Any]] = field(default_factory=list)
    rollback_events: list[dict[str, Any]] = field(default_factory=list)
    telemetry_healthy: bool = True

    @property
    def avg_latency_ms(self) -> float:
        if not self.latencies_ms:
            return 0.0
        return round(sum(self.latencies_ms) / len(self.latencies_ms), 3)

    @property
    def avg_plan_completeness(self) -> float:
        if not self.plan_completeness_scores:
            return 0.0
        return round(sum(self.plan_completeness_scores) / len(self.plan_completeness_scores), 3)

    @property
    def objective_completion_rate(self) -> float:
        if self.canary_requests == 0:
            return 0.0
        return round(self.objective_completions / self.canary_requests, 3)

    @property
    def constraint_compliance_rate(self) -> float:
        if self.canary_requests == 0:
            return 1.0
        return round(max(0.0, 1.0 - (self.constraint_violations / self.canary_requests)), 3)

    @property
    def has_sufficient_evidence(self) -> bool:
        """Stop condition: missing evidence is NEVER interpreted as success."""
        return self.canary_requests >= 5

    @property
    def health_status(self) -> str:
        """Categorical health status enforcing evidence thresholds."""
        if self.circuit_breaker_tripped:
            return "CIRCUIT_BREAKER_TRIPPED"
        if not self.telemetry_healthy:
            return "TELEMETRY_UNHEALTHY"
        if self.consecutive_failures > 0:
            return "DEGRADED"
        if not self.has_sufficient_evidence:
            return "INSUFFICIENT_EVIDENCE"
        return "HEALTHY"

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_requests": self.total_requests,
            "canary_requests": self.canary_requests,
            "baseline_requests": self.baseline_requests,
            "canary_successes": self.canary_successes,
            "canary_failures": self.canary_failures,
            "consecutive_failures": self.consecutive_failures,
            "constraint_violations": self.constraint_violations,
            "circuit_breaker_tripped": self.circuit_breaker_tripped,
            "rollback_triggered": self.rollback_triggered,
            "last_failure_reason": self.last_failure_reason,
            "last_updated": self.last_updated,
            "objective_completions": self.objective_completions,
            "avg_latency_ms": self.avg_latency_ms,
            "avg_plan_completeness": self.avg_plan_completeness,
            "objective_completion_rate": self.objective_completion_rate,
            "constraint_compliance_rate": self.constraint_compliance_rate,
            "retries_count": self.retries_count,
            "replanning_count": self.replanning_count,
            "circuit_breaker_events_count": len(self.circuit_breaker_events),
            "rollback_events_count": len(self.rollback_events),
            "telemetry_healthy": self.telemetry_healthy,
            "has_sufficient_evidence": self.has_sufficient_evidence,
            "health_status": self.health_status,
        }


@dataclass(frozen=True)
class ShadowComparisonResult:
    """Telemetry captured from side-by-side shadow execution."""
    goal: str
    baseline_step_count: int
    candidate_step_count: int
    baseline_latency_ms: float
    candidate_latency_ms: float
    constraint_compliant: bool
    candidate_matched_or_exceeded: bool
    timestamp: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "baseline_step_count": self.baseline_step_count,
            "candidate_step_count": self.candidate_step_count,
            "baseline_latency_ms": round(self.baseline_latency_ms, 3),
            "candidate_latency_ms": round(self.candidate_latency_ms, 3),
            "constraint_compliant": self.constraint_compliant,
            "candidate_matched_or_exceeded": self.candidate_matched_or_exceeded,
            "timestamp": self.timestamp,
        }


class SubsystemCanaryRouter:
    """
    Router that dispatches planning queries between baseline production engine
    and approved candidate, enforcing shadow evaluation, bounded canary limits,
    and automatic fail-closed circuit breaking.
    """

    def __init__(
        self,
        baseline_engine: Any = None,
        candidate_engine: Any = None,
        candidate_artifact: CandidateArtifact | None = None,
        policy: CanaryPolicy | None = None,
        rollback_callback: Callable[[str], Any] | None = None,
    ) -> None:
        self.baseline_engine = baseline_engine or BaselinePlanningEngine()
        self.candidate_engine = candidate_engine
        self.candidate_artifact = candidate_artifact
        self.policy = policy or CanaryPolicy(enabled=False)
        self.metrics = CanaryHealthMetrics()
        self.rollback_callback = rollback_callback
        self.shadow_log: list[ShadowComparisonResult] = []

    def set_policy(self, policy: CanaryPolicy) -> None:
        """Update canary policy."""
        self.policy = policy

    def is_telemetry_available(self) -> bool:
        """Check if operational telemetry recording is active and healthy."""
        return self.metrics.telemetry_healthy

    def set_telemetry_healthy(self, healthy: bool) -> None:
        """Set telemetry health status."""
        self.metrics.telemetry_healthy = healthy

    def emergency_disable(self, reason: str = "Emergency manual disable invoked") -> None:
        """
        Instantly disable canary routing and trip circuit breaker without executing candidate code.
        Guarantees immediate 100% fallback to baseline.
        """
        self._trip_circuit_breaker(reason)

    def is_canary_eligible(self, goal: str, context: Mapping[str, Any] | None = None) -> bool:
        """
        Check if query is eligible for canary routing under policy.
        Enforces candidate approval, candidate hash integrity, telemetry liveness,
        and task risk exclusion.
        """
        if not self.policy.enabled or self.metrics.circuit_breaker_tripped:
            return False

        if self.candidate_engine is None or self.candidate_artifact is None:
            return False

        # Invariant: Candidate must have approved status in artifact
        if self.candidate_artifact.status != CandidateStatus.APPROVED:
            return False

        # Invariant: Approval cannot survive candidate modification
        # Revalidate candidate file on disk against approved SHA-256
        cand_path = Path(self.candidate_artifact.candidate_file_path)
        if cand_path.is_file():
            try:
                cand_bytes = cand_path.read_bytes()
                current_hash = hashlib.sha256(cand_bytes).hexdigest()
                if current_hash != self.candidate_artifact.candidate_sha256:
                    # Candidate code was altered! Invalidate candidate and refuse routing
                    self.metrics.circuit_breaker_tripped = True
                    self.policy = CanaryPolicy(enabled=False)
                    return False
            except Exception:
                return False

        # Telemetry check: missing or unreliable telemetry stops candidate routing
        if self.policy.require_telemetry_liveness and not self.is_telemetry_available():
            return False

        # Check exclusions first: high-impact, sensitive, irreversible or restricted operations
        lower_goal = goal.lower()
        task_type = str(context.get("task_type", "")).lower() if context else ""
        risk_level = str(context.get("risk_level", "")).lower() if context else ""
        is_irreversible = bool(context.get("is_irreversible", False)) if context else False

        if is_irreversible or risk_level in ("high", "critical", "sensitive", "restricted"):
            return False

        if any(ex in lower_goal for ex in self.policy.excluded_tasks) or any(
            ex in task_type for ex in self.policy.excluded_tasks
        ):
            return False

        # Check scenario / task eligibility: explicitly classified, low-risk planning and analysis tasks
        eligible = any(kw in lower_goal for kw in self.policy.eligible_tasks) or any(
            kw in task_type for kw in self.policy.eligible_tasks
        )
        if not eligible and hasattr(self.policy, "eligible_scenarios"):
            eligible = any(kw in lower_goal for kw in self.policy.eligible_scenarios)

        return eligible

    def evaluate_shadow(
        self,
        goal: str,
        context: Mapping[str, Any] | None = None,
    ) -> tuple[Any, ShadowComparisonResult | None]:
        """
        Execute baseline for production caller while shadow-evaluating candidate.
        Production caller ALWAYS receives baseline output.
        """
        lessons = context.get("approved_lessons") if context else None
        constraints = context.get("user_constraints") if context else None

        # 1. Baseline execution (authoritative production result)
        t0 = time.perf_counter()
        base_plan, base_cost = self.baseline_engine.prepare_plan(
            goal,
            experience_lessons=lessons,
            user_constraints=constraints,
        )
        t_base = (time.perf_counter() - t0) * 1000

        comparison = None
        # 2. Candidate shadow evaluation (non-authoritative telemetry)
        if self.candidate_engine is not None:
            try:
                t1 = time.perf_counter()
                cand_plan, cand_cost = self.candidate_engine.prepare_plan(
                    goal,
                    experience_lessons=lessons,
                    user_constraints=constraints,
                )
                t_cand = (time.perf_counter() - t1) * 1000

                # Validate constraints
                compliant = True
                if constraints:
                    for c in constraints:
                        kw = str(c).replace("no ", "").replace("skip ", "").strip().lower()
                        if any(kw in s.task.lower() and "no" not in s.task.lower() for s in cand_plan.steps):
                            compliant = False

                comparison = ShadowComparisonResult(
                    goal=goal,
                    baseline_step_count=len(base_plan.steps),
                    candidate_step_count=len(cand_plan.steps),
                    baseline_latency_ms=t_base,
                    candidate_latency_ms=t_cand,
                    constraint_compliant=compliant,
                    candidate_matched_or_exceeded=(len(cand_plan.steps) >= len(base_plan.steps) and compliant),
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                self.shadow_log.append(comparison)

            except Exception:
                # Shadow execution error must NEVER interrupt baseline caller
                pass

        return (base_plan, base_cost), comparison

    def route_plan(
        self,
        goal: str,
        context: Mapping[str, Any] | None = None,
    ) -> tuple[Any, str]:
        """
        Route request to either candidate or baseline according to canary policy.
        Returns ((plan, cost_estimate), route_source).
        """
        self.metrics.total_requests += 1
        now = datetime.now(timezone.utc).isoformat()
        self.metrics.last_updated = now

        lessons = context.get("approved_lessons") if context else None
        constraints = context.get("user_constraints") if context else None

        # Determine route
        should_route_canary = False
        if self.is_canary_eligible(goal, context):
            # Deterministic bounded routing using hash seed
            traffic_seed = int(hashlib.md5(f"{goal}_{self.metrics.total_requests}".encode()).hexdigest(), 16) % 1000
            threshold = int(self.policy.traffic_fraction * 1000)
            if traffic_seed < threshold:
                should_route_canary = True

        # Route to canary
        if should_route_canary:
            # Telemetry liveness check during routing
            if self.policy.require_telemetry_liveness and not self.is_telemetry_available():
                self.metrics.baseline_requests += 1
                base_res = self.baseline_engine.prepare_plan(
                    goal,
                    experience_lessons=lessons,
                    user_constraints=constraints,
                )
                return base_res, "baseline_fallback"

            self.metrics.canary_requests += 1
            t0 = time.perf_counter()
            try:
                cand_plan, cand_cost = self.candidate_engine.prepare_plan(
                    goal,
                    experience_lessons=lessons,
                    user_constraints=constraints,
                )
                dur = (time.perf_counter() - t0) * 1000
                self.metrics.latencies_ms.append(dur)

                # Check constraint compliance
                if constraints and self.policy.strict_constraint_compliance:
                    for c in constraints:
                        kw = str(c).replace("no ", "").replace("skip ", "").strip().lower()
                        steps = cand_plan.steps if hasattr(cand_plan, "steps") else (cand_plan.get("steps", []) if isinstance(cand_plan, dict) else [])
                        for s in steps:
                            task_str = s.task if hasattr(s, "task") else (s.get("task", "") if isinstance(s, dict) else str(s))
                            if kw in task_str.lower() and "no" not in task_str.lower():
                                raise ConstraintViolationError(f"Canary plan violated negative user constraint: '{c}'")

                # Metrics recording
                steps = cand_plan.steps if hasattr(cand_plan, "steps") else (cand_plan.get("steps", []) if isinstance(cand_plan, dict) else [])
                completeness = 1.0 if len(steps) > 0 else 0.0
                self.metrics.plan_completeness_scores.append(completeness)
                self.metrics.objective_completions += 1
                self.metrics.canary_successes += 1
                self.metrics.consecutive_failures = 0

                if context:
                    if "retries_count" in context:
                        self.metrics.retries_count += int(context["retries_count"])
                    if "replanning_count" in context:
                        self.metrics.replanning_count += int(context["replanning_count"])

                return (cand_plan, cand_cost), "canary"

            except ConstraintViolationError as e:
                # Immediate circuit-breaker activation on constraint violation!
                self.metrics.canary_failures += 1
                self.metrics.consecutive_failures += 1
                self.metrics.constraint_violations += 1
                self.metrics.last_failure_reason = str(e)

                if self.policy.immediate_trip_on_constraint_violation:
                    self._trip_circuit_breaker(f"Immediate circuit breaker activation on constraint violation: {e}")

                # Fall back to baseline immediately
                self.metrics.baseline_requests += 1
                base_res = self.baseline_engine.prepare_plan(
                    goal,
                    experience_lessons=lessons,
                    user_constraints=constraints,
                )
                return base_res, "baseline_fallback"

            except Exception as e:
                # Canary failure! Record failure and update circuit breaker
                self.metrics.canary_failures += 1
                self.metrics.consecutive_failures += 1
                self.metrics.last_failure_reason = str(e)

                # Check if rollback threshold is tripped
                if self.metrics.consecutive_failures >= self.policy.max_consecutive_failures:
                    self._trip_circuit_breaker(f"Consecutive failures threshold reached ({self.metrics.consecutive_failures})")

                # Fall back to baseline immediately
                self.metrics.baseline_requests += 1
                base_res = self.baseline_engine.prepare_plan(
                    goal,
                    experience_lessons=lessons,
                    user_constraints=constraints,
                )
                return base_res, "baseline_fallback"

        # Default: Route to baseline
        self.metrics.baseline_requests += 1
        base_res = self.baseline_engine.prepare_plan(
            goal,
            experience_lessons=lessons,
            user_constraints=constraints,
        )
        return base_res, "baseline"

    def _trip_circuit_breaker(self, reason: str) -> None:
        """
        Trip circuit breaker: disable canary routing, record telemetry event,
        trigger rollback callback.
        """
        now = datetime.now(timezone.utc).isoformat()
        self.metrics.circuit_breaker_tripped = True
        self.metrics.rollback_triggered = True
        event = {
            "event": "circuit_breaker_tripped",
            "reason": reason,
            "timestamp": now,
            "canary_requests": self.metrics.canary_requests,
            "canary_failures": self.metrics.canary_failures,
            "constraint_violations": self.metrics.constraint_violations,
        }
        self.metrics.circuit_breaker_events.append(event)
        self.metrics.rollback_events.append(event)
        self.policy = CanaryPolicy(enabled=False)

        if self.rollback_callback is not None:
            try:
                self.rollback_callback(reason)
            except Exception:
                pass
                self.rollback_callback(reason)
            except Exception:
                pass
