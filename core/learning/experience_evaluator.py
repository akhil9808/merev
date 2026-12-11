from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from core.learning.learning_artifacts import LearningArtifact


_ALLOWED_DECISIONS = {
    "accepted",
    "rejected",
    "needs_review",
}


@dataclass(frozen=True)
class ExperienceEvaluationResult:
    """
    Evaluation result for an internally learned LearningArtifact.

    This evaluates experiential evidence only.

    It does not:
    - persist artifacts
    - approve artifacts
    - promote artifacts
    - execute strategies
    - modify plans
    - modify source code
    """

    artifact_id: str
    decision: str
    evaluation_confidence: float
    evidence_score: float
    consistency_score: float
    utility_score: float
    applicability_score: float
    reasons: tuple[str, ...] = ()
    evaluator: str = ""
    evaluated_at: str = ""
    metadata: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if not str(self.artifact_id).strip():
            raise ValueError("artifact_id must not be empty.")

        if self.decision not in _ALLOWED_DECISIONS:
            raise ValueError(
                f"Unsupported evaluation decision: {self.decision}"
            )

        for name in (
            "evaluation_confidence",
            "evidence_score",
            "consistency_score",
            "utility_score",
            "applicability_score",
        ):
            value = float(getattr(self, name))

            if not 0.0 <= value <= 1.0:
                raise ValueError(
                    f"{name} must be between 0.0 and 1.0."
                )

    @property
    def accepted(self) -> bool:
        return self.decision == "accepted"

    @property
    def requires_review(self) -> bool:
        return self.decision == "needs_review"


class ExperienceArtifactEvaluator:
    """
    Deterministic evaluator for experiential LearningArtifact candidates.

    The evaluator validates whether the artifact has enough internally
    observed evidence to become a reusable learning candidate.

    It deliberately does not perform persistence or governance actions.
    """

    evaluator_name = "deterministic_experience_artifact_evaluator"

    minimum_evidence_score = 0.60
    minimum_applicability_score = 0.50
    acceptance_threshold = 0.70
    review_threshold = 0.45

    @staticmethod
    def _clamp(value: float) -> float:
        return max(0.0, min(1.0, float(value)))

    @staticmethod
    def _evidence_score(
        artifact: LearningArtifact,
    ) -> float:
        experience_count = len(
            tuple(artifact.source_experience_ids or ())
        )

        evidence_count = len(
            tuple(artifact.evidence_ids or ())
        )

        if experience_count == 0 or evidence_count == 0:
            return 0.0

        experience_signal = min(
            1.0,
            experience_count / 3.0,
        )

        evidence_signal = min(
            1.0,
            evidence_count / 3.0,
        )

        return (
            (experience_signal * 0.60)
            + (evidence_signal * 0.40)
        )

    @staticmethod
    def _consistency_score(
        artifact: LearningArtifact,
    ) -> float:
        # Prefer actual post-creation artifact applications when they
        # exist. These are direct evidence of how the reusable artifact
        # performs after it was created.
        application_success_count = int(artifact.success_count)
        application_failure_count = int(artifact.failure_count)

        application_total = (
            application_success_count
            + application_failure_count
        )

        if application_total > 0:
            observed_success_rate = (
                application_success_count / application_total
            )
        else:
            # Before the first application, use the historical
            # experiences that produced the artifact. Historical
            # evidence and post-creation application evidence remain
            # separate populations.
            historical_success_count = int(
                artifact.historical_success_count
            )
            historical_failure_count = int(
                artifact.historical_failure_count
            )

            historical_total = (
                historical_success_count
                + historical_failure_count
            )

            if historical_total <= 0:
                return 0.0

            observed_success_rate = (
                historical_success_count / historical_total
            )

        # The artifact's utility should agree with observed outcomes.
        utility_alignment = 1.0 - abs(
            float(artifact.utility) - observed_success_rate
        )

        return ExperienceArtifactEvaluator._clamp(
            (observed_success_rate * 0.70)
            + (utility_alignment * 0.30)
        )

    @staticmethod
    def _utility_score(
        artifact: LearningArtifact,
    ) -> float:
        return ExperienceArtifactEvaluator._clamp(
            float(artifact.utility)
        )

    @staticmethod
    def _applicability_score(
        artifact: LearningArtifact,
    ) -> float:
        task_class_signal = (
            1.0
            if str(artifact.task_class or "").strip()
            else 0.0
        )

        conditions_signal = (
            1.0
            if artifact.conditions
            else 0.0
        )

        applicability_signal = (
            1.0
            if artifact.applicability
            else 0.0
        )

        return (
            (task_class_signal * 0.40)
            + (conditions_signal * 0.30)
            + (applicability_signal * 0.30)
        )

    def evaluate(
        self,
        artifact: LearningArtifact,
    ) -> ExperienceEvaluationResult:
        if not isinstance(artifact, LearningArtifact):
            raise TypeError(
                "artifact must be a LearningArtifact"
            )

        reasons: list[str] = []

        evidence_score = self._evidence_score(artifact)
        consistency_score = self._consistency_score(artifact)
        utility_score = self._utility_score(artifact)
        applicability_score = self._applicability_score(artifact)

        if evidence_score <= 0.0:
            reasons.append(
                "artifact_has_no_experience_evidence"
            )
        elif evidence_score < self.minimum_evidence_score:
            reasons.append(
                "experience_evidence_below_threshold"
            )

        if applicability_score < self.minimum_applicability_score:
            reasons.append(
                "applicability_context_below_threshold"
            )

        if consistency_score <= 0.0:
            reasons.append(
                "insufficient_outcome_consistency_evidence"
            )

        evaluation_confidence = (
            (evidence_score * 0.30)
            + (consistency_score * 0.30)
            + (utility_score * 0.20)
            + (applicability_score * 0.20)
        )

        evaluation_confidence = self._clamp(
            evaluation_confidence
        )

        if evidence_score <= 0.0:
            decision = "rejected"

        elif applicability_score < self.minimum_applicability_score:
            decision = "rejected"

        elif (
            evidence_score >= self.minimum_evidence_score
            and consistency_score >= self.acceptance_threshold
            and applicability_score >= self.minimum_applicability_score
            and evaluation_confidence >= self.acceptance_threshold
        ):
            decision = "accepted"

        elif evaluation_confidence >= self.review_threshold:
            decision = "needs_review"

        else:
            decision = "rejected"

        if not reasons:
            reasons.append(
                "artifact_meets_current_experience_evaluation_policy"
            )

        return ExperienceEvaluationResult(
            artifact_id=artifact.artifact_id,
            decision=decision,
            evaluation_confidence=evaluation_confidence,
            evidence_score=evidence_score,
            consistency_score=consistency_score,
            utility_score=utility_score,
            applicability_score=applicability_score,
            reasons=tuple(reasons),
            evaluator=self.evaluator_name,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            metadata={
                "acceptance_threshold": self.acceptance_threshold,
                "review_threshold": self.review_threshold,
            },
        )


__all__ = [
    "ExperienceArtifactEvaluator",
    "ExperienceEvaluationResult",
]
