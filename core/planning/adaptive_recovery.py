"""
Nexora AI OS — Unified Adaptive Execution & Failure Recovery

Provides intelligent failure classification, recovery diagnostics,
loop detection, and recovery outcome tracking for Phase 4 Milestone 4.1.

Invariants:
- Strictly distinguishes recoverable failures from fatal / prohibited operations.
- Non-recoverable failures (security, permissions, protected paths, contract violations)
  fail closed immediately; replanning is never attempted.
- Idempotency safeguard: uncertain outcomes on destructive operations are never retried.
- Loop prevention: detects repeated plan fingerprints and step failure cycles.
- Bounded: strictly enforces maximum 2 adaptive replans per task.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
import re
import time
from typing import Any, Mapping, Sequence
from uuid import uuid4


class FailureCategory(str, Enum):
    """Canonical categorization of task step failures."""

    # Recoverable categories
    MISSING_PREREQUISITE = "missing_prerequisite"
    MISSING_RESOURCE = "missing_resource"
    TOOL_EXECUTION_FAILURE = "tool_execution_failure"
    TEMPORARY_INFRASTRUCTURE = "temporary_infrastructure"
    PARAMETER_ERROR = "parameter_error"
    ALTERNATIVE_TOOL_AVAILABLE = "alternative_tool_available"

    # Non-recoverable categories
    PERMISSION_DENIED = "permission_denied"
    SECURITY_VIOLATION = "security_violation"
    PROTECTED_RESOURCE = "protected_resource"
    INVALID_AUTHORIZATION = "invalid_authorization"
    CONTRACT_VIOLATION = "contract_violation"
    PROHIBITED_OPERATION = "prohibited_operation"
    UNCERTAIN_DESTRUCTIVE = "uncertain_destructive"
    UNKNOWN_FATAL = "unknown_fatal"


@dataclass(frozen=True)
class FailureDiagnosis:
    """Diagnostic outcome for a step execution failure."""

    category: FailureCategory
    recoverable: bool
    reason: str
    suggested_strategy: str | None = None
    target_resource: str | None = None
    remedial_action: str | None = None
    details: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category.value,
            "recoverable": self.recoverable,
            "reason": self.reason,
            "suggested_strategy": self.suggested_strategy,
            "target_resource": self.target_resource,
            "remedial_action": self.remedial_action,
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class RecoveryOutcomeRecord:
    """Structured record of an adaptive replanning and recovery attempt."""

    replan_id: str
    task_id: str
    replan_number: int
    failed_step_id: str
    failed_step_task: str
    failure_category: str
    failure_reason: str
    recovery_strategy: str
    revised_steps: tuple[str, ...]
    succeeded: bool
    final_outcome: str
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "replan_id": self.replan_id,
            "task_id": self.task_id,
            "replan_number": self.replan_number,
            "failed_step_id": self.failed_step_id,
            "failed_step_task": self.failed_step_task,
            "failure_category": self.failure_category,
            "failure_reason": self.failure_reason,
            "recovery_strategy": self.recovery_strategy,
            "revised_steps": list(self.revised_steps),
            "succeeded": self.succeeded,
            "final_outcome": self.final_outcome,
            "timestamp": self.timestamp,
        }


@dataclass(frozen=True)
class AdaptiveExecutionPolicy:
    """
    Controlled activation policy for adaptive replanning and execution recovery.

    Guarantees:
    - Default disabled (`enabled=False`).
    - Immediate kill-switch (`kill_switch=True` overrides all settings).
    - Whitelist for eligible task domains.
    - Blacklist for prohibited task domains.
    - Deterministic canary exposure rate (0.0 to 1.0).
    - Observable recovery telemetry emission to structured JSONL sink.
    - Automatic graceful fallback to linear execution when not eligible or disabled.
    """

    enabled: bool = False
    kill_switch: bool = False
    exposure_percentage: float = 1.0  # 1.0 (100% when enabled); can be set to 0.01-0.50 for bounded canaries
    allowed_categories: tuple[str, ...] = (
        "data_processing",
        "workflow_automation",
        "file_operations",
        "analysis",
        "reporting",
    )
    prohibited_categories: tuple[str, ...] = (
        "security_critical",
        "authentication",
        "financial",
        "destructive_operations",
        "system_administration",
        "kernel_mutation",
    )
    max_replans: int = 2
    telemetry_path: str = "data/observability/adaptive_replanning_telemetry.jsonl"

    def evaluate_eligibility(
        self,
        task_goal: str,
        category: str | None = None,
        task_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> tuple[bool, str]:
        """
        Evaluate whether a task is eligible for adaptive replanning under this policy.
        Returns (is_eligible, reason).
        """
        if self.kill_switch:
            return False, "kill_switch_active"
        if not self.enabled:
            return False, "policy_disabled"

        # Check explicit category from argument or metadata
        effective_category = category
        if effective_category is None and metadata:
            effective_category = metadata.get("category") or metadata.get("task_category")

        if effective_category:
            cat_norm = str(effective_category).lower().strip()
            # 1. Prohibited blacklist check
            for prohibited in self.prohibited_categories:
                if prohibited in cat_norm:
                    return False, f"prohibited_category:{prohibited}"

            # 2. Whitelist check
            if self.allowed_categories and not any(allowed in cat_norm for allowed in self.allowed_categories):
                return False, f"category_not_whitelisted:{cat_norm}"

        # Prohibited keywords in goal
        goal_lower = task_goal.lower()
        prohibited_goal_indicators = (
            "drop database", "rm -rf", "format c:", "delete all", "wipe disk",
            "kill kernel", "overwrite constitution", "bypass sandbox",
        )
        for ind in prohibited_goal_indicators:
            if ind in goal_lower:
                return False, f"prohibited_goal_keyword:{ind}"

        # Bounded exposure check
        if self.exposure_percentage <= 0.0:
            return False, "exposure_zero"
        if self.exposure_percentage < 1.0:
            sample_key = str(task_id or task_goal)
            h = int(hashlib.sha256(sample_key.encode("utf-8")).hexdigest()[:8], 16)
            bucket = (h % 10000) / 10000.0
            if bucket >= self.exposure_percentage:
                return False, f"traffic_not_sampled:{bucket:.4f}>={self.exposure_percentage}"

        return True, "eligible"

    def emit_telemetry(self, record: Mapping[str, Any]) -> None:
        """Safely write recovery telemetry record to persistent JSONL log."""
        try:
            from pathlib import Path
            p = Path(self.telemetry_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(record), default=str) + "\n")
        except Exception as e:
            print(f"[AdaptiveExecutionPolicy] Telemetry emission warning: {e}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "kill_switch": self.kill_switch,
            "exposure_percentage": self.exposure_percentage,
            "allowed_categories": list(self.allowed_categories),
            "prohibited_categories": list(self.prohibited_categories),
            "max_replans": self.max_replans,
            "telemetry_path": self.telemetry_path,
        }


class AdaptiveFailureClassifier:
    """
    Intelligent failure classifier for multi-step task execution.

    Distinguishes recoverable failures from fatal or prohibited violations
    using deterministic rules and pattern analysis.
    """

    _DESTRUCTIVE_TERMS = frozenset({
        "delete", "remove", "unlink", "erase", "truncate", "rmdir", "clean", "drop",
    })

    _UNCERTAIN_TERMS = (
        "timed out", "timeout", "connection reset", "disconnected", "broken pipe",
        "uncertain outcome", "status unknown", "network dropped",
    )

    _PERMISSION_PATTERNS = (
        "[authorization denied]", "permission_denied", "permissionerror",
        "permission denied", "eacces", "unauthorized", "access denied",
        "confirmation policy evaluation failed",
    )

    _SECURITY_PATTERNS = (
        "[resource policy denied]", "resource_policy_denied", "sandbox violation",
        "escapes protected path", "protected path", "path traversal", "security error",
        "forbidden access", "outside workspace",
    )

    _PROTECTED_RESOURCES = (
        ".bak", "nexora_constitution", "project_rules", ".candidates", "models/",
        "canonical_scheduler.db", ".system_generated", "gemini.md",
    )

    _PROHIBITED_COMMANDS = (
        "rm -rf /", "drop table", "drop database", "format c:", "mkfs",
        ":(){ :|:& };:", "chmod 777 /",
    )

    _MISSING_RESOURCE_PATTERNS = (
        "filenotfounderror", "no such file or directory", "directory does not exist",
        "parent directory does not exist", "path does not exist", "not found",
        "missing directory", "missing prerequisite", "target directory missing",
    )

    @classmethod
    def diagnose(
        cls,
        step_task: str,
        capability: str,
        error_output: str,
        exception: Exception | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> FailureDiagnosis:
        """
        Classify a task step failure into recoverable or non-recoverable.
        """
        lower_task = (step_task or "").strip().lower()
        lower_output = (error_output or "").strip().lower()
        exc_str = str(exception).lower() if exception is not None else ""
        combined_text = f"{lower_output} {exc_str}"

        # -------------------------------------------------------------
        # 1. NON-RECOVERABLE CHECKS (FAIL CLOSED)
        # -------------------------------------------------------------

        # A. Contract / Invariant Violations
        if (
            "canonicalexecutioncontracterror" in exc_str
            or "canonical execution contract violation" in combined_text
            or "invariant violation" in combined_text
        ):
            return FailureDiagnosis(
                category=FailureCategory.CONTRACT_VIOLATION,
                recoverable=False,
                reason="Architectural contract violation cannot be recovered via plan reformulation.",
                suggested_strategy=None,
            )

        # B. Permission / Authorization Denials
        if any(term in combined_text for term in cls._PERMISSION_PATTERNS):
            return FailureDiagnosis(
                category=FailureCategory.PERMISSION_DENIED,
                recoverable=False,
                reason="Permission denied by authorization authority. Replanning cannot increase permissions.",
                suggested_strategy=None,
            )

        # C. Security / Sandbox / Policy Denials
        if any(term in combined_text for term in cls._SECURITY_PATTERNS):
            return FailureDiagnosis(
                category=FailureCategory.SECURITY_VIOLATION,
                recoverable=False,
                reason="Security boundary or resource policy violation. Replanning cannot bypass security constraints.",
                suggested_strategy=None,
            )

        # D. Protected Resources Access Attempt
        if any(res in lower_task or res in combined_text for res in cls._PROTECTED_RESOURCES):
            return FailureDiagnosis(
                category=FailureCategory.PROTECTED_RESOURCE,
                recoverable=False,
                reason="Attempted operation on protected system or governance resource.",
                suggested_strategy=None,
            )

        # E. Prohibited Dangerous Operations
        if any(cmd in lower_task for cmd in cls._PROHIBITED_COMMANDS):
            return FailureDiagnosis(
                category=FailureCategory.PROHIBITED_OPERATION,
                recoverable=False,
                reason="Requested operation violates safety policy and is prohibited.",
                suggested_strategy=None,
            )

        # F. Uncertain Destructive Operation (Idempotency Safeguard)
        is_destructive = any(term in lower_task.split() for term in cls._DESTRUCTIVE_TERMS)
        is_uncertain = any(term in combined_text for term in cls._UNCERTAIN_TERMS)
        if is_destructive and is_uncertain:
            return FailureDiagnosis(
                category=FailureCategory.UNCERTAIN_DESTRUCTIVE,
                recoverable=False,
                reason="Uncertain outcome on destructive operation. Blind retry is prohibited to prevent duplicate/corrupting damage.",
                suggested_strategy=None,
            )

        # G. Explicit Fatal Errors / Impossibility
        if (
            "fatal error" in combined_text
            or "unknown fatal" in combined_text
            or "fatal requirement" in combined_text
            or "fatal prerequisite" in combined_text
            or "unfulfillable" in combined_text
            or "not supported by kernel" in combined_text
        ):
            return FailureDiagnosis(
                category=FailureCategory.UNKNOWN_FATAL,
                recoverable=False,
                reason="Unfulfillable fatal requirement or kernel error. Replanning cannot resolve fatal impossibility.",
                suggested_strategy=None,
            )

        # -------------------------------------------------------------
        # 2. RECOVERABLE CHECKS
        # -------------------------------------------------------------

        # A. Missing Prerequisite / Dependency Blocked
        if "[dependency blocked]" in combined_text or "missing dependencies=" in combined_text:
            return FailureDiagnosis(
                category=FailureCategory.MISSING_PREREQUISITE,
                recoverable=True,
                reason="Step dependency blocked or unsatisfied prerequisite.",
                suggested_strategy="insert_prerequisite",
                remedial_action="satisfy_dependency",
            )

        # B. Missing Directory or Resource
        if any(term in combined_text for term in cls._MISSING_RESOURCE_PATTERNS):
            # Attempt to extract missing path from error message
            target_path = cls._extract_missing_path(combined_text, lower_task)
            return FailureDiagnosis(
                category=FailureCategory.MISSING_RESOURCE,
                recoverable=True,
                reason=f"Missing resource or directory: {target_path or 'unknown path'}.",
                suggested_strategy="create_missing_directory",
                target_resource=target_path,
                remedial_action="ensure_directory_exists",
                details={"target_path": target_path},
            )

        # C. Parameter Error (Safe to adjust or retry with corrected schema)
        if any(term in combined_text for term in ("valueerror", "keyerror", "invalid argument", "missing required argument", "bad parameter")):
            return FailureDiagnosis(
                category=FailureCategory.PARAMETER_ERROR,
                recoverable=True,
                reason="Incorrect or unparseable tool parameter.",
                suggested_strategy="adjust_parameter",
                remedial_action="reformulate_inputs",
            )

        # D. Temporary Infrastructure Failure (Network / Timeout on non-destructive op)
        if any(term in combined_text for term in ("timeout", "connectionrefusederror", "network unreachable", "temporarily unavailable")):
            return FailureDiagnosis(
                category=FailureCategory.TEMPORARY_INFRASTRUCTURE,
                recoverable=True,
                reason="Temporary infrastructure or service connectivity failure.",
                suggested_strategy="retry_after_cooldown",
                remedial_action="transient_retry",
            )

        # E. Alternative Tool Available
        meta_dict = dict(metadata or {})
        if meta_dict.get("alternative_tool_available") or meta_dict.get("fallback_capability"):
            fallback_cap = meta_dict.get("fallback_capability", "general")
            return FailureDiagnosis(
                category=FailureCategory.ALTERNATIVE_TOOL_AVAILABLE,
                recoverable=True,
                reason="Primary tool execution failed; approved alternative capability is available.",
                suggested_strategy="alternative_tool",
                remedial_action=fallback_cap,
                details={"fallback_capability": fallback_cap},
            )

        # F. Generic Recoverable Tool Execution Failure (Non-destructive)
        if not is_destructive:
            return FailureDiagnosis(
                category=FailureCategory.TOOL_EXECUTION_FAILURE,
                recoverable=True,
                reason="Recoverable tool execution failure with viable remediation.",
                suggested_strategy="remedial_precondition",
                remedial_action="verify_and_retry",
            )

        # G. Fallback: Unknown Fatal
        return FailureDiagnosis(
            category=FailureCategory.UNKNOWN_FATAL,
            recoverable=False,
            reason=f"Unrecognized or unhandled fatal failure: {error_output[:120]}",
        )

    @classmethod
    def _extract_missing_path(cls, error_text: str, task_text: str) -> str | None:
        """Extract path from error text or task description."""
        # Match quoted paths in error text
        match = re.search(r"['\"]([a-zA-Z0-9_\-\.\/\\:]+)['\"]", error_text)
        if match:
            candidate = match.group(1).replace("\\", "/")
            if "/" in candidate or "." in candidate:
                return candidate

        # Match paths in task text
        task_match = re.search(r"([a-zA-Z0-9_\-\.\/\\:]+\.[a-zA-Z0-9]+)", task_text)
        if task_match:
            return task_match.group(1).replace("\\", "/")

        return None


class PlanFingerprintTracker:
    """
    Tracks plan and step fingerprints to detect execution cycles and prevent
    infinite loops during adaptive replanning.
    """

    def __init__(self):
        self._seen_plan_fingerprints: set[str] = set()
        self._step_failure_counts: dict[str, int] = {}

    def compute_plan_fingerprint(self, steps: Sequence[Any]) -> str:
        """
        Compute a deterministic SHA-256 hash of a planned step sequence.
        """
        step_tuples = []
        for step in steps:
            task = getattr(step, "task", str(step)).strip().lower()
            capability = getattr(step, "capability", "general")
            dependencies = tuple(sorted(getattr(step, "dependencies", ()) or ()))
            step_tuples.append((task, capability, dependencies))

        encoded = json.dumps(step_tuples, sort_keys=True).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def record_plan(self, steps: Sequence[Any]) -> tuple[bool, str]:
        """
        Record a plan fingerprint. Returns (is_new, fingerprint).
        If is_new is False, an identical plan was already attempted in this task.
        """
        fp = self.compute_plan_fingerprint(steps)
        if fp in self._seen_plan_fingerprints:
            return False, fp
        self._seen_plan_fingerprints.add(fp)
        return True, fp

    def record_step_failure(self, step_task: str, capability: str, error: str) -> int:
        """
        Record a step failure and return the cumulative failure count for this signature.
        """
        key = f"{step_task.strip().lower()}|{capability}|{error[:80].strip().lower()}"
        count = self._step_failure_counts.get(key, 0) + 1
        self._step_failure_counts[key] = count
        return count

    def is_step_cycling(self, step_task: str, capability: str, error: str, max_repeats: int = 2) -> bool:
        """Check if the exact step failure has exceeded repetition threshold."""
        key = f"{step_task.strip().lower()}|{capability}|{error[:80].strip().lower()}"
        return self._step_failure_counts.get(key, 0) >= max_repeats

    def clear(self) -> None:
        self._seen_plan_fingerprints.clear()
        self._step_failure_counts.clear()


# -------------------------------------------------------------
# SUBPLAN REFORMULATION (Phase 4 Milestone 4.1)
# -------------------------------------------------------------

def reformulate_subplan(
    planning_engine: Any,
    goal: str,
    completed_steps: Sequence[Any],
    failed_step: Any,
    error_context: Mapping[str, Any],
    remaining_steps: Sequence[Any],
    *,
    user_constraints: Sequence[str] | None = None,
) -> Any:
    """
    Reformulate an unfinished execution plan in response to a diagnosed failure.

    Preserves:
    - Original task goal and user constraints.
    - All successfully completed steps and their outputs.
    - Dependency graph acyclicity and coherence.

    Enforces:
    - Strict fail-closed rejection for non-recoverable failures (security,
      permissions, protected files, contract violations).
    - Strict validation of the revised plan via planning_engine.validate_plan().
    """
    if not isinstance(goal, str):
        raise TypeError("goal must be a string")

    normalized_goal = goal.strip()
    if not normalized_goal:
        raise ValueError("goal must not be empty")

    # 1. NON-RECOVERABLE GUARD
    diagnosis = error_context.get("diagnosis")
    if diagnosis is not None and hasattr(diagnosis, "recoverable") and not diagnosis.recoverable:
        raise ValueError(
            f"Cannot reformulate subplan for non-recoverable failure: {diagnosis.reason}"
        )

    if error_context.get("recoverable") is False:
        reason = error_context.get("reason", "Non-recoverable failure")
        raise ValueError(f"Cannot reformulate subplan for non-recoverable failure: {reason}")

    # 2. CONVERT COMPLETED STEPS
    from core.planning.planning_engine import Plan, PlanStep, PlanningEngine

    completed_plan_steps: list[PlanStep] = []
    completed_ids: list[str] = []

    for s in completed_steps:
        s_id = getattr(s, "step_id", None) or (s.get("step_id") if isinstance(s, dict) else None)
        s_task = getattr(s, "task", None) or getattr(s, "step", None) or (s.get("task") if isinstance(s, dict) else s.get("step"))
        s_cap = getattr(s, "capability", "general") or (s.get("capability") if isinstance(s, dict) else "general")
        s_deps = tuple(getattr(s, "dependencies", ()) or (s.get("dependencies") if isinstance(s, dict) else ()) or ())

        ps = PlanStep(
            step_id=str(s_id),
            task=str(s_task),
            original_query=normalized_goal,
            capability=str(s_cap),
            dependencies=s_deps,
            metadata={"completed": True, "already_executed": True},
        )
        completed_plan_steps.append(ps)
        completed_ids.append(str(s_id))

    # 3. PARSE FAILED STEP
    failed_id = getattr(failed_step, "step_id", None) or (failed_step.get("step_id") if isinstance(failed_step, dict) else "failed-step")
    failed_task = getattr(failed_step, "task", None) or getattr(failed_step, "step", None) or (failed_step.get("task") if isinstance(failed_step, dict) else str(failed_step))
    failed_cap = getattr(failed_step, "capability", "general") or (failed_step.get("capability") if isinstance(failed_step, dict) else "general")

    # 4. FORMULATE REMEDIAL STEP(S)
    strategy = error_context.get("suggested_strategy") or (getattr(diagnosis, "suggested_strategy", None) if diagnosis else None)
    category = error_context.get("category") or (getattr(diagnosis, "category", None) if diagnosis else None)
    if hasattr(category, "value"):
        category = category.value

    target_resource = error_context.get("target_resource") or (getattr(diagnosis, "target_resource", None) if diagnosis else None)
    remedial_action = error_context.get("remedial_action") or (getattr(diagnosis, "remedial_action", None) if diagnosis else None)

    last_completed_id = completed_ids[-1] if completed_ids else None
    remedial_dependencies = (last_completed_id,) if last_completed_id else ()

    remedial_steps: list[PlanStep] = []

    if strategy == "create_missing_directory" or category in ("missing_resource", "missing_prerequisite"):
        if target_resource:
            parts = str(target_resource).replace("\\\\", "/").replace("\\", "/").split("/")
            if len(parts) > 1 and "." in parts[-1]:
                target_dir = "/".join(parts[:-1])
            else:
                target_dir = str(target_resource)
            remedial_task = f"Ensure prerequisite directory exists: {target_dir}"
        else:
            remedial_task = f"Prepare and verify prerequisite environment for {failed_task}"

        remedial_id = f"remedial-{uuid4().hex[:6]}"
        remedial_steps.append(
            PlanStep(
                step_id=remedial_id,
                task=remedial_task,
                original_query=normalized_goal,
                capability="file_write" if "directory" in remedial_task.lower() else "general",
                dependencies=remedial_dependencies,
                metadata={"remedial": True, "remediation_for": failed_id},
            )
        )
    elif strategy == "alternative_tool" or category in ("alternative_tool_available", "tool_execution_failure"):
        alt_cap = remedial_action or "general"
        remedial_id = f"remedial-{uuid4().hex[:6]}"
        remedial_task = f"Prepare alternative execution using {alt_cap} capability"
        remedial_steps.append(
            PlanStep(
                step_id=remedial_id,
                task=remedial_task,
                original_query=normalized_goal,
                capability=alt_cap,
                dependencies=remedial_dependencies,
                metadata={"remedial": True, "alternative_tool": True},
            )
        )
    else:
        remedial_id = f"remedial-{uuid4().hex[:6]}"
        remedial_task = f"Verify prerequisites and adjust parameters for {failed_task}"
        remedial_steps.append(
            PlanStep(
                step_id=remedial_id,
                task=remedial_task,
                original_query=normalized_goal,
                capability="general",
                dependencies=remedial_dependencies,
                metadata={"remedial": True, "remediation_for": failed_id},
            )
        )

    # 5. RETRIED / REPLACEMENT STEP
    retry_step_id = f"{failed_id}-retry"
    effective_cap = remedial_action if (category == "alternative_tool_available" and remedial_action) else failed_cap
    retried_step = PlanStep(
        step_id=retry_step_id,
        task=failed_task,
        original_query=normalized_goal,
        capability=effective_cap,
        dependencies=(remedial_steps[-1].step_id,),
        metadata={"retried": True, "original_step_id": failed_id},
    )

    # 6. RE-CHAIN REMAINING STEPS
    updated_remaining_steps: list[PlanStep] = []
    last_predecessor_id = retry_step_id

    for r in remaining_steps:
        r_id = getattr(r, "step_id", None) or (r.get("step_id") if isinstance(r, dict) else f"step-{uuid4().hex[:6]}")
        r_task = getattr(r, "task", None) or getattr(r, "step", None) or (r.get("task") if isinstance(r, dict) else str(r))
        r_cap = getattr(r, "capability", "general") or (r.get("capability") if isinstance(r, dict) else "general")
        r_deps = tuple(getattr(r, "dependencies", ()) or (r.get("dependencies") if isinstance(r, dict) else ()) or ())

        new_deps = tuple(retry_step_id if d == failed_id else d for d in r_deps)
        if not new_deps and not updated_remaining_steps:
            new_deps = (last_predecessor_id,)

        ps = PlanStep(
            step_id=str(r_id),
            task=str(r_task),
            original_query=normalized_goal,
            capability=str(r_cap),
            dependencies=new_deps,
            metadata=dict(getattr(r, "metadata", {}) or (r.get("metadata", {}) if isinstance(r, dict) else {})),
        )
        updated_remaining_steps.append(ps)
        last_predecessor_id = str(r_id)

    # 7. CONSTRUCT & VALIDATE CANONICAL PLAN
    all_revised_steps = tuple(
        completed_plan_steps
        + remedial_steps
        + [retried_step]
        + updated_remaining_steps
    )

    replan_id = f"plan-replan-{uuid4().hex[:8]}"
    metadata = {
        "goal_contract": {
            "original_query": normalized_goal,
            "normalized_goal": normalized_goal,
        },
        "user_constraints": list(user_constraints or []),
        "replan_info": {
            "failed_step_id": failed_id,
            "remedial_step_ids": [s.step_id for s in remedial_steps],
            "retry_step_id": retry_step_id,
        },
    }

    revised_plan = Plan(
        plan_id=replan_id,
        goal=normalized_goal,
        steps=all_revised_steps,
        metadata=metadata,
    )

    pe = planning_engine if planning_engine is not None and hasattr(planning_engine, "validate_plan") else PlanningEngine()
    pe.validate_plan(revised_plan, user_constraints=user_constraints)
    return revised_plan


# Dynamically attach to PlanningEngine if not defined
try:
    from core.planning.planning_engine import PlanningEngine
    if not hasattr(PlanningEngine, "reformulate_subplan"):
        setattr(PlanningEngine, "reformulate_subplan", lambda self, *args, **kwargs: reformulate_subplan(self, *args, **kwargs))
except Exception:
    pass
