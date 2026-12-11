"""
Nexora AI OS — Cognitive Weakness Detector.

Analyzes operational execution traces, episodic memory, and cognitive evaluation
results to detect recurrent weaknesses in Nexora's existing intelligence.

Measurable weaknesses include:
- Recurrent capability failures across multiple executions.
- Incomplete plans or low objective completion rates.
- Ineffective parameter adaptations or failed replanning.
- Plan incoherence or constraint contradictions.
- Stale, contradictory, or ineffective memory recall.

Transforms detected weaknesses into evidence-backed candidate lessons for the
governed self-improvement architecture.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import re
from typing import Any, Iterable, Mapping, Optional, Sequence


@dataclass(frozen=True)
class CognitiveWeakness:
    """
    Represents an evidence-backed weakness detected in Nexora's intelligence.
    """

    weakness_id: str
    category: str  # "capability_failure", "low_objective_completion", "ineffective_adaptation", "planning_incoherence", "memory_staleness"
    affected_subsystem: str  # "planning_engine", "tool_system", "memory_hub", "execution_runtime", "decision_engine"
    description: str
    occurrence_count: int
    confidence: float
    root_cause_hypothesis: str
    proposed_improvement: str
    sample_queries: tuple[str, ...] = ()
    sample_error_traces: tuple[str, ...] = ()
    supporting_record_ids: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_candidate_lesson(self) -> dict[str, Any]:
        """Convert weakness into a candidate lesson for MemoryHub.stage_learning()."""
        candidate_id = f"weakness-{self.weakness_id}"
        return {
            "candidate_id": candidate_id,
            "type": "experience_lesson",
            "subject": f"cognitive_weakness:{self.affected_subsystem}:{self.category}",
            "lesson": (
                f"Cognitive weakness detected in {self.affected_subsystem}: {self.description}. "
                f"Hypothesis: {self.root_cause_hypothesis}. "
                f"Proposed improvement: {self.proposed_improvement}."
            ),
            "status": "pending_review",
            "supporting_experience_ids": list(self.supporting_record_ids),
            "sample_size": self.occurrence_count,
            "success_count": 0,
            "failure_count": self.occurrence_count,
            "success_rate": 0.0,
            "confidence_score": self.confidence,
            "metadata": {
                "weakness_id": self.weakness_id,
                "category": self.category,
                "affected_subsystem": self.affected_subsystem,
                "root_cause_hypothesis": self.root_cause_hypothesis,
                "proposed_improvement": self.proposed_improvement,
                "sample_queries": list(self.sample_queries),
                **dict(self.metadata),
            },
        }


class WeaknessDetector:
    """
    Detects architectural and operational weaknesses in Nexora's intelligence subsystems.
    """

    def __init__(self, min_recurrence: int = 2) -> None:
        if min_recurrence < 1:
            raise ValueError("min_recurrence must be at least 1")
        self._min_recurrence = min_recurrence
        print("[WeaknessDetector] Ready")

    # ---------------------------------------------------------
    # LEGACY / STATE-BASED DETECTION (Preserved for compatibility)
    # ---------------------------------------------------------

    def detect(
        self,
        state: dict,
    ) -> list:
        weaknesses = []

        memory_count = state.get("memory_count", 0)
        reflection_depth = state.get("reflection_depth", 0)
        planning_nodes = state.get("planning_nodes", 0)
        ontology_concepts = state.get("ontology_concepts", 0)

        if memory_count < 25:
            weaknesses.append("Long-term memory is limited")

        if reflection_depth < 5:
            weaknesses.append("Reflection depth is shallow")

        if planning_nodes < 10:
            weaknesses.append("Planning graph complexity is low")

        if ontology_concepts < 20:
            weaknesses.append("Ontology coverage is limited")

        return weaknesses

    # ---------------------------------------------------------
    # OPERATIONAL COGNITIVE WEAKNESS DETECTION
    # ---------------------------------------------------------

    def detect_cognitive_weaknesses(
        self,
        execution_records: Iterable[Mapping[str, Any]],
        *,
        min_recurrence: int | None = None,
    ) -> list[CognitiveWeakness]:
        """
        Scan operational execution records and extract recurrent cognitive weaknesses.
        Filters out isolated, one-off events (strictly requires >= min_recurrence).
        """
        threshold = min_recurrence if min_recurrence is not None else self._min_recurrence
        clusters: dict[str, dict[str, Any]] = {}

        for rec in execution_records or ():
            if not isinstance(rec, (dict, Mapping)):
                continue

            record_id = str(rec.get("trace_id") or rec.get("execution_id") or rec.get("id") or "").strip()
            task_or_query = str(rec.get("query") or rec.get("task") or rec.get("goal") or "").strip()
            tool = str(rec.get("tool_name") or rec.get("tool") or "").strip().lower()
            capability = str(rec.get("capability") or rec.get("capability_type") or "").strip().lower()
            error_msg = str(rec.get("error") or rec.get("error_message") or rec.get("reason") or "").strip()

            status = str(rec.get("status") or "").lower()
            is_success = bool(rec.get("success", False)) if "success" in rec else (status == "success")
            completeness = float(rec.get("completeness_score", 1.0 if is_success else 0.0))
            objective_satisfied = bool(rec.get("objective_satisfied", is_success))

            replan_occurred = bool(rec.get("replan_occurred") or rec.get("replan_count", 0) > 0)
            adaptation_applied = bool(rec.get("adaptation_applied", False))
            adaptation_success = bool(rec.get("adaptation_success", False))

            contradictions = list(rec.get("contradictions_detected") or [])

            # 1. Planning Incoherence & Constraint Violations
            if contradictions:
                key = f"planning_incoherence:planning_engine:contradiction"
                if key not in clusters:
                    clusters[key] = {
                        "category": "planning_incoherence",
                        "affected_subsystem": "planning_engine",
                        "description": "Formulated plans repeatedly contained contradictory steps or constraint violations",
                        "root_cause_hypothesis": "GoalDecomposer generated mutually exclusive operations or bypassed user negative constraints",
                        "proposed_improvement": "Enforce strict pre-execution constraint filtering and mutually exclusive action checks",
                        "queries": [],
                        "errors": [],
                        "record_ids": [],
                        "count": 0,
                    }
                clusters[key]["count"] += 1
                if task_or_query and task_or_query not in clusters[key]["queries"]:
                    clusters[key]["queries"].append(task_or_query)
                if contradictions:
                    clusters[key]["errors"].extend(contradictions[:2])
                if record_id and record_id not in clusters[key]["record_ids"]:
                    clusters[key]["record_ids"].append(record_id)

            # 2. Ineffective Adaptation or Replanning
            if (replan_occurred or adaptation_applied) and (not is_success or completeness < 0.5):
                subsystem = "decision_engine" if adaptation_applied else "planning_engine"
                key = f"ineffective_adaptation:{subsystem}:fallback_failure"
                if key not in clusters:
                    clusters[key] = {
                        "category": "ineffective_adaptation",
                        "affected_subsystem": subsystem,
                        "description": "Adaptive replanning or parameter adaptation repeatedly failed to recover task success",
                        "root_cause_hypothesis": "Alternative strategy selection chose inadequate fallbacks or repeated flawed assumptions",
                        "proposed_improvement": "Introduce diversified fallback strategy synthesis and deeper failure diagnostics",
                        "queries": [],
                        "errors": [],
                        "record_ids": [],
                        "count": 0,
                    }
                clusters[key]["count"] += 1
                if task_or_query and task_or_query not in clusters[key]["queries"]:
                    clusters[key]["queries"].append(task_or_query)
                if error_msg and error_msg not in clusters[key]["errors"]:
                    clusters[key]["errors"].append(error_msg)
                if record_id and record_id not in clusters[key]["record_ids"]:
                    clusters[key]["record_ids"].append(record_id)

            # 3. Capability / Tool Failure
            elif (tool or capability) and (not is_success or status in ("error", "failed")):
                target = tool or capability or "general"
                key = f"capability_failure:tool_system:{target}"
                if key not in clusters:
                    clusters[key] = {
                        "category": "capability_failure",
                        "affected_subsystem": "tool_system",
                        "description": f"Recurrent execution failures in capability/tool '{target}'",
                        "root_cause_hypothesis": f"Tool '{target}' crashed or failed to handle requested inputs",
                        "proposed_improvement": f"Harden '{target}' input validation and introduce robust fallback handler",
                        "queries": [],
                        "errors": [],
                        "record_ids": [],
                        "count": 0,
                    }
                clusters[key]["count"] += 1
                if task_or_query and task_or_query not in clusters[key]["queries"]:
                    clusters[key]["queries"].append(task_or_query)
                if error_msg and error_msg not in clusters[key]["errors"]:
                    clusters[key]["errors"].append(error_msg)
                if record_id and record_id not in clusters[key]["record_ids"]:
                    clusters[key]["record_ids"].append(record_id)

            # 4. Low Objective Completion (Substantive Failure)
            elif not objective_satisfied or completeness < 0.6:
                key = f"low_objective_completion:planning_engine:unfulfilled_requirements"
                if key not in clusters:
                    clusters[key] = {
                        "category": "low_objective_completion",
                        "affected_subsystem": "planning_engine",
                        "description": "Executed tasks repeatedly resulted in low objective completeness scores",
                        "root_cause_hypothesis": "Plans failed to decompose multi-part requirements into complete sub-tasks",
                        "proposed_improvement": "Expand goal decomposition granularity and verify requirement coverage before execution",
                        "queries": [],
                        "errors": [],
                        "record_ids": [],
                        "count": 0,
                    }
                clusters[key]["count"] += 1
                if task_or_query and task_or_query not in clusters[key]["queries"]:
                    clusters[key]["queries"].append(task_or_query)
                if error_msg and error_msg not in clusters[key]["errors"]:
                    clusters[key]["errors"].append(error_msg)
                if record_id and record_id not in clusters[key]["record_ids"]:
                    clusters[key]["record_ids"].append(record_id)

        # Filter by minimum recurrence threshold
        weaknesses: list[CognitiveWeakness] = []
        for key, data in sorted(clusters.items()):
            count = data["count"]
            if count < threshold:
                continue

            weakness_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
            confidence = min(0.95, 0.5 + (count * 0.15))

            weaknesses.append(
                CognitiveWeakness(
                    weakness_id=weakness_id,
                    category=data["category"],
                    affected_subsystem=data["affected_subsystem"],
                    description=data["description"],
                    occurrence_count=count,
                    confidence=round(confidence, 2),
                    root_cause_hypothesis=data["root_cause_hypothesis"],
                    proposed_improvement=data["proposed_improvement"],
                    sample_queries=tuple(data["queries"][:5]),
                    sample_error_traces=tuple(data["errors"][:5]),
                    supporting_record_ids=tuple(data["record_ids"][:10]),
                )
            )

        return weaknesses

    def detect_and_stage(
        self,
        memory_hub: Any,
        execution_records: Iterable[Mapping[str, Any]],
        *,
        min_recurrence: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Discover cognitive weaknesses from execution records and stage them
        into MemoryHub.stage_learning() in pending_review status.
        """
        weaknesses = self.detect_cognitive_weaknesses(execution_records, min_recurrence=min_recurrence)
        staged: list[dict[str, Any]] = []

        stage_fn = getattr(memory_hub, "stage_learning", None)
        if not callable(stage_fn):
            raise TypeError("memory_hub must expose callable stage_learning()")

        for weakness in weaknesses:
            lesson = weakness.to_candidate_lesson()
            candidate_id = lesson.get("candidate_id", weakness.weakness_id)
            try:
                try:
                    res = stage_fn(lesson)
                except TypeError:
                    res = stage_fn(candidate_id, lesson)
                staged.append(res if isinstance(res, dict) else lesson)
            except Exception:
                continue

        return staged

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "status": "ready",
            "min_recurrence": self._min_recurrence,
        }
