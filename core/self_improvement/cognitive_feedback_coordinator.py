"""
Nexora AI OS — Cognitive Feedback Coordinator.

Connects runtime execution outcomes into one coherent operational learning cycle:
OBSERVE → UNDERSTAND → RECALL → REASON → PLAN → EXECUTE → EVALUATE → REFLECT →
LEARN → IDENTIFY WEAKNESS → PROPOSE IMPROVEMENT → VERIFY → CONTINUE.

Coordinates:
- Objective evaluation evidence recording in episodic memory.
- Recurrent pattern abstraction via ExperienceLearner (minimum 2 experiences).
- Cognitive weakness detection via WeaknessDetector (minimum 2 recurrences).
- Capability gap detection via CapabilityGapDetector (minimum 2 recurrences).
- Governed proposal synthesis into ImprovementProposalStore (pending_review).

Invariants:
- User instructions always take precedence over learned preferences.
- Permissions and security governance remain authoritative.
- Fail-safe: learning/proposal failures never disrupt user-facing task execution.
- Bounded: single cycle execution per invocation, no infinite recursion.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Mapping, Sequence
import uuid

from core.evaluation.objective_evaluator import (
    CognitiveBaselineEvaluator,
    ObjectiveEvaluationResult,
)
from core.learning.experience_adapter import ReflectionToExperienceAdapter
from core.learning.experience_evaluator import ExperienceArtifactEvaluator
from core.learning.experience_learner import ExperienceLearner
from core.learning.experience_lesson_adapter import ExperienceLessonAdapter
from core.learning.learning_artifacts import ExperienceRecord
from core.self_improvement.capability_gap_detector import CapabilityGapDetector
from core.self_improvement.improvement_proposal_store import (
    ImprovementProposalStore,
)
from core.self_improvement.improvement_proposal_synthesizer import (
    ImprovementProposalSynthesizer,
)
from core.self_improvement.weakness_detector import (
    CognitiveWeakness,
    WeaknessDetector,
)

logger = logging.getLogger("CognitiveFeedbackCoordinator")


class CognitiveFeedbackCoordinator:
    """
    Coordinates post-execution evaluation evidence, experience abstraction,
    cognitive weakness detection, and governed improvement proposal staging.
    """

    def __init__(
        self,
        *,
        memory_hub: Any = None,
        proposal_store: ImprovementProposalStore | None = None,
        weakness_detector: WeaknessDetector | None = None,
        gap_detector: CapabilityGapDetector | None = None,
        proposal_synthesizer: ImprovementProposalSynthesizer | None = None,
        min_recurrence: int = 2,
    ) -> None:
        self.memory_hub = memory_hub
        self.proposal_store = proposal_store
        self.weakness_detector = weakness_detector or WeaknessDetector(min_recurrence=min_recurrence)
        self.gap_detector = gap_detector or CapabilityGapDetector(min_recurrence=min_recurrence)
        self.proposal_synthesizer = proposal_synthesizer or ImprovementProposalSynthesizer()
        self.min_recurrence = min_recurrence
        self._experience_learner = ExperienceLearner()
        self._experience_evaluator = ExperienceArtifactEvaluator()

    def process_feedback_cycle(
        self,
        *,
        user_input: str,
        results: Sequence[Mapping[str, Any]],
        objective_eval: ObjectiveEvaluationResult,
        experience: ExperienceRecord | None = None,
        task_id: str | None = None,
        user_constraints: Sequence[str] | None = None,
        replan_count: int = 0,
        replan_strategy: Any = None,
    ) -> dict[str, Any]:
        """
        Execute one bounded, non-recursive cognitive feedback cycle based on actual
        runtime execution evidence.
        """
        report: dict[str, Any] = {
            "task_id": task_id,
            "evidence_recorded": False,
            "learning_candidate_staged": False,
            "staged_learning_candidate_id": None,
            "weaknesses_detected": 0,
            "staged_weakness_ids": [],
            "gaps_detected": 0,
            "staged_gap_ids": [],
            "proposals_synthesized": 0,
            "staged_proposal_ids": [],
        }

        # -------------------------------------------------------------
        # 1. OBSERVE & RECORD EXECUTION EVIDENCE
        # -------------------------------------------------------------
        trace_id = f"trace-{uuid.uuid4().hex[:12]}"
        tools_used = [
            str(r.get("tool") or "").strip()
            for r in results
            if isinstance(r, (dict, Mapping)) and r.get("tool")
        ]
        evidence_entry = {
            "trace_id": trace_id,
            "task_id": str(task_id or "direct_run"),
            "query": user_input,
            "task": user_input,
            "user_constraints": list(user_constraints or []),
            "status": "success" if objective_eval.satisfied else "failure",
            "success": objective_eval.satisfied,
            "objective_satisfied": objective_eval.satisfied,
            "completeness_score": objective_eval.completeness_score,
            "planning_quality": objective_eval.planning_quality,
            "execution_reliability": objective_eval.execution_reliability,
            "replan_occurred": replan_count > 0,
            "replan_count": replan_count,
            "missing_requirements": list(objective_eval.missing_requirements),
            "contradictions_detected": list(objective_eval.contradictions_detected),
            "step_count": len(results),
            "tools_used": tools_used,
            "tool": tools_used[0] if tools_used else "none",
            "reason": objective_eval.reasons[0] if objective_eval.reasons else "",
            "timestamp": time.time(),
        }

        if self.memory_hub is not None:
            if not hasattr(self.memory_hub, "episodic_memory") or self.memory_hub.episodic_memory is None:
                self.memory_hub.episodic_memory = []

            if isinstance(self.memory_hub.episodic_memory, list):
                self.memory_hub.episodic_memory.append(evidence_entry)
                report["evidence_recorded"] = True

            # If experience is available, store in memory_hub experiences
            if experience is not None:
                if not hasattr(self.memory_hub, "experiences"):
                    self.memory_hub.experiences = []
                if isinstance(self.memory_hub.experiences, list):
                    self.memory_hub.experiences.append(experience)

        # -------------------------------------------------------------
        # 2. EXPERIENCE-BASED LEARNING (RECURRENT PATTERNS ONLY)
        # -------------------------------------------------------------
        if self.memory_hub is not None and hasattr(self.memory_hub, "experiences"):
            experiences_list = [
                e for e in getattr(self.memory_hub, "experiences", [])
                if isinstance(e, ExperienceRecord)
            ]
            if len(experiences_list) >= self._experience_learner.MIN_EXPERIENCES:
                try:
                    artifact_candidate_id = f"artifact-{uuid.uuid4().hex[:8]}"
                    candidate_artifact = self._experience_learner.build_candidate(
                        experiences_list,
                        artifact_id=artifact_candidate_id,
                    )
                    if candidate_artifact is not None:
                        eval_res = self._experience_evaluator.evaluate(candidate_artifact)
                        candidate_lesson = None
                        if eval_res.accepted:
                            try:
                                candidate_lesson = ExperienceLessonAdapter().to_experience_lesson(
                                    candidate_artifact,
                                    eval_res,
                                )
                            except Exception:
                                candidate_lesson = None
                        if candidate_lesson is None and (eval_res.accepted or eval_res.requires_review):
                            candidate_id = candidate_artifact.artifact_id
                            lesson_text = (
                                candidate_artifact.principle
                                or candidate_artifact.strategy
                                or "Replay effective actions"
                            )
                            candidate_lesson = {
                                "type": "experience_lesson",
                                "candidate_id": candidate_id,
                                "lesson": lesson_text,
                                "subject": f"task class '{candidate_artifact.task_class}'",
                                "supporting_experience_ids": list(candidate_artifact.source_experience_ids),
                                "success_count": int(candidate_artifact.historical_success_count),
                                "failure_count": int(candidate_artifact.historical_failure_count),
                                "sample_size": int(candidate_artifact.historical_sample_count),
                                "success_rate": 1.0 if candidate_artifact.historical_sample_count else 0.0,
                                "confidence": float(candidate_artifact.confidence),
                                "content_fingerprint": candidate_id,
                                "source": "episodic_experience",
                                "status": "pending_review",
                                "evaluation_decision": eval_res.decision,
                            }
                        if candidate_lesson and hasattr(self.memory_hub, "stage_learning"):
                            staged = self.memory_hub.stage_learning(candidate_lesson)
                            report["learning_candidate_staged"] = True
                            report["staged_learning_candidate_id"] = candidate_lesson.get("candidate_id")
                except Exception as learn_err:
                    logger.debug(f"[CognitiveFeedbackCoordinator] Experience learning skipped: {learn_err}")

        # -------------------------------------------------------------
        # 3. COGNITIVE WEAKNESS DETECTION (RECURRENT FAILURES ONLY)
        # -------------------------------------------------------------
        if self.memory_hub is not None:
            episodic_records = getattr(self.memory_hub, "episodic_memory", []) or []
            try:
                detected_weaknesses = self.weakness_detector.detect_cognitive_weaknesses(
                    episodic_records,
                    min_recurrence=self.min_recurrence,
                )
                report["weaknesses_detected"] = len(detected_weaknesses)
                if detected_weaknesses and hasattr(self.memory_hub, "stage_learning"):
                    staged_weaknesses = self.weakness_detector.detect_and_stage(
                        self.memory_hub,
                        episodic_records,
                        min_recurrence=self.min_recurrence,
                    )
                    report["staged_weakness_ids"] = [
                        w.get("candidate_id", w.get("id"))
                        for w in staged_weaknesses
                        if isinstance(w, dict)
                    ]
            except Exception as weak_err:
                logger.debug(f"[CognitiveFeedbackCoordinator] Weakness detection skipped: {weak_err}")

        # -------------------------------------------------------------
        # 4. CAPABILITY GAP DETECTION (RECURRENT TOOL/CAPABILITY GAPS)
        # -------------------------------------------------------------
        if self.memory_hub is not None:
            episodic_records = getattr(self.memory_hub, "episodic_memory", []) or []
            try:
                gaps = self.gap_detector.detect_gaps(episodic_records)
                report["gaps_detected"] = len(gaps)
                if gaps and hasattr(self.memory_hub, "stage_learning"):
                    staged_gaps = self.gap_detector.detect_and_stage(
                        self.memory_hub,
                        episodic_records,
                    )
                    report["staged_gap_ids"] = [
                        g.get("candidate_id", g.get("id"))
                        for g in staged_gaps
                        if isinstance(g, dict)
                    ]
            except Exception as gap_err:
                logger.debug(f"[CognitiveFeedbackCoordinator] Capability gap detection skipped: {gap_err}")

        # -------------------------------------------------------------
        # 5. GOVERNED IMPROVEMENT PROPOSAL SYNTHESIS
        # -------------------------------------------------------------
        if self.memory_hub is not None and self.proposal_store is not None:
            try:
                approved_lessons = []
                if hasattr(self.memory_hub, "get_approved_experience_lessons"):
                    approved_lessons = self.memory_hub.get_approved_experience_lessons()

                if approved_lessons:
                    proposals = self.proposal_synthesizer.synthesize(approved_lessons)
                    report["proposals_synthesized"] = len(proposals)
                    staged_prop_ids = []
                    for prop in proposals:
                        prop_id = prop.get("proposal_id") or f"prop-{prop.get('spec', {}).get('capability', 'imp')}-{uuid.uuid4().hex[:6]}"
                        prop["proposal_id"] = prop_id
                        stored = self.proposal_store.add(prop)
                        if stored:
                            staged_prop_ids.append(stored.get("proposal_id"))
                    report["staged_proposal_ids"] = staged_prop_ids
            except Exception as prop_err:
                logger.debug(f"[CognitiveFeedbackCoordinator] Proposal synthesis skipped: {prop_err}")

        return report
