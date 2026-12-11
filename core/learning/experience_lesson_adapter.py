from __future__ import annotations

from typing import Any

from core.learning.experience_evaluator import (
    ExperienceEvaluationResult,
)
from core.learning.learning_artifacts import LearningArtifact


class ExperienceLessonAdapter:
    """
    Compatibility adapter from the canonical LearningArtifact model
    to Nexora's existing experience_lesson contract.

    This adapter is intentionally non-governing.

    It does not:
    - persist learning
    - stage learning
    - approve learning
    - promote learning
    - execute strategies
    - modify plans
    - modify source code

    The returned object is a candidate representation. The existing
    MemoryHub staging/governance path remains responsible for the
    pending-review and approval lifecycle.
    """

    minimum_sample_size = 3
    source = "episodic_experience"

    @staticmethod
    def _validate_artifact(
        artifact: LearningArtifact,
    ) -> None:
        if not isinstance(artifact, LearningArtifact):
            raise TypeError(
                "artifact must be a LearningArtifact"
            )

        if not str(artifact.artifact_id).strip():
            raise ValueError(
                "artifact_id must not be empty."
            )

        experience_ids = tuple(
            artifact.source_experience_ids or ()
        )

        if len(experience_ids) < (
            ExperienceLessonAdapter.minimum_sample_size
        ):
            raise ValueError(
                "experience_lesson requires at least "
                f"{ExperienceLessonAdapter.minimum_sample_size} "
                "supporting experiences."
            )

        if not artifact.evidence_ids:
            raise ValueError(
                "experience_lesson requires evidence_ids."
            )

        if artifact.historical_success_count < 0:
            raise ValueError(
                "historical_success_count must not be negative."
            )

        if artifact.historical_failure_count < 0:
            raise ValueError(
                "historical_failure_count must not be negative."
            )

        historical_sample_size = (
            artifact.historical_success_count
            + artifact.historical_failure_count
        )

        if historical_sample_size != (
            artifact.historical_sample_count
        ):
            raise ValueError(
                "historical_success_count + "
                "historical_failure_count must equal "
                "historical_sample_count."
            )

        if historical_sample_size != len(experience_ids):
            raise ValueError(
                "historical success/failure counts must equal "
                "the number of supporting experiences."
            )

        sample_size = historical_sample_size

        success_rate = (
            artifact.historical_success_count / sample_size
            if sample_size
            else 0.0
        )

        if not 0.0 <= success_rate <= 1.0:
            raise ValueError(
                "success_rate must be between 0.0 and 1.0."
            )

        if not 0.0 <= float(artifact.confidence) <= 1.0:
            raise ValueError(
                "confidence must be between 0.0 and 1.0."
            )

    @staticmethod
    def _validate_evaluation(
        artifact: LearningArtifact,
        evaluation: ExperienceEvaluationResult,
    ) -> None:
        if not isinstance(
            evaluation,
            ExperienceEvaluationResult,
        ):
            raise TypeError(
                "evaluation must be an "
                "ExperienceEvaluationResult"
            )

        if evaluation.artifact_id != artifact.artifact_id:
            raise ValueError(
                "evaluation artifact_id does not match "
                "artifact_id."
            )

        if evaluation.decision != "accepted":
            raise ValueError(
                "ExperienceLessonAdapter requires an "
                "accepted evaluation."
            )

    @staticmethod
    def _content_fingerprint(
        *,
        lesson: str,
        subject: str,
        supporting_experience_ids: tuple[str, ...],
    ) -> str:
        """
        Produce a deterministic compatibility fingerprint.

        hashlib is deliberately used here rather than timestamps,
        UUIDs, or runtime state so identical accepted artifacts
        produce identical candidate representations.
        """
        import hashlib

        canonical = "|".join(
            (
                lesson.strip(),
                subject.strip(),
                *sorted(
                    str(value).strip()
                    for value in supporting_experience_ids
                ),
            )
        )

        return hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _learning_artifact_metadata(
        artifact: LearningArtifact,
    ) -> dict[str, Any]:
        return {
            "artifact_id": artifact.artifact_id,
            "artifact_type": artifact.artifact_type,
            "created_at": artifact.created_at,
            "principle": artifact.principle,
            "strategy": artifact.strategy,
            "task_class": artifact.task_class,
            "conditions": list(artifact.conditions),
            "applicability": list(artifact.applicability),
            "exclusions": list(artifact.exclusions),
            "expected_outcome": artifact.expected_outcome,
            "failure_warnings": list(
                artifact.failure_warnings
            ),
            "utility": float(artifact.utility),
            "version": int(artifact.version),
            "source_experience_ids": list(
                artifact.source_experience_ids
            ),
            "evidence_ids": list(
                artifact.evidence_ids
            ),
            "confidence": float(artifact.confidence),
            "historical_sample_count": int(
                artifact.historical_sample_count
            ),
            "historical_success_count": int(
                artifact.historical_success_count
            ),
            "historical_failure_count": int(
                artifact.historical_failure_count
            ),
            "retrieval_count": int(
                artifact.retrieval_count
            ),
            "application_count": int(
                artifact.application_count
            ),
            "success_count": int(
                artifact.success_count
            ),
            "failure_count": int(
                artifact.failure_count
            ),
            "status": artifact.status,
            "supersedes_artifact_id": artifact.supersedes_artifact_id,
            "metadata": dict(artifact.metadata),
        }

    def to_experience_lesson(
        self,
        artifact: LearningArtifact,
        evaluation: ExperienceEvaluationResult,
    ) -> dict[str, Any]:
        """
        Convert an accepted LearningArtifact into the existing
        experience_lesson representation.

        The returned status remains "candidate". MemoryHub is
        expected to change lifecycle state when/if this candidate
        enters the governed staging path.
        """
        self._validate_artifact(artifact)
        self._validate_evaluation(
            artifact,
            evaluation,
        )

        supporting_experience_ids = tuple(
            str(value).strip()
            for value in artifact.source_experience_ids
        )

        lesson = str(
            artifact.principle
            or artifact.strategy
        ).strip()

        if not lesson:
            raise ValueError(
                "experience_lesson requires a non-empty "
                "principle or strategy."
            )

        subject = (
            f"task class '{artifact.task_class}'"
            if str(artifact.task_class).strip()
            else "experiential strategy"
        )

        # An initial experience lesson represents the historical
        # experiences that produced the artifact. Post-creation
        # application counters remain separate and must not be
        # presented as historical lesson evidence.
        sample_size = artifact.historical_sample_count

        success_rate = (
            artifact.historical_success_count / sample_size
        )

        confidence = float(artifact.confidence)

        candidate = {
            "type": "experience_lesson",
            "candidate_id": artifact.artifact_id,
            "lesson": lesson,
            "subject": subject,
            "supporting_experience_ids": list(
                supporting_experience_ids
            ),
            "success_count": int(
                artifact.historical_success_count
            ),
            "failure_count": int(
                artifact.historical_failure_count
            ),
            "sample_size": int(sample_size),
            "success_rate": float(success_rate),
            "confidence": confidence,
            "confidence_score": round(
                confidence * 100
            ),
            "content_fingerprint": (
                self._content_fingerprint(
                    lesson=lesson,
                    subject=subject,
                    supporting_experience_ids=(
                        supporting_experience_ids
                    ),
                )
            ),
            "source": self.source,
            "status": "candidate",

            # Preserve the new evaluation boundary explicitly.
            "evaluation_decision": evaluation.decision,
            "evaluation_confidence": float(
                evaluation.evaluation_confidence
            ),
            "evaluation_reasons": tuple(
                evaluation.reasons
            ),
            "evaluation_scores": {
                "evidence_score": float(
                    evaluation.evidence_score
                ),
                "consistency_score": float(
                    evaluation.consistency_score
                ),
                "utility_score": float(
                    evaluation.utility_score
                ),
                "applicability_score": float(
                    evaluation.applicability_score
                ),
            },
            "evaluation_metadata": dict(
                evaluation.metadata or {}
            ),
            "learning_artifact": (
                self._learning_artifact_metadata(
                    artifact
                )
            ),
        }

        return candidate


__all__ = [
    "ExperienceLessonAdapter",
]
