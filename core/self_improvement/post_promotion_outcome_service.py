"""Governed post-promotion outcome -> learning evidence boundary.

IMP-024 deliberately keeps post-promotion observation separate from:
    - rollback authority
    - learning approval
    - proposal approval
    - upgrade execution

The service converts an observed promoted-upgrade outcome into the
canonical OutcomeRecord / ExperienceRecord structures and, when enough
experience evidence exists, uses the existing ExperienceLearner ->
ExperienceArtifactEvaluator -> ExperienceLessonAdapter path.

Any staged learning candidate remains pending_review in MemoryHub.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from core.learning.experience_evaluator import (
    ExperienceArtifactEvaluator,
)
from core.learning.experience_learner import (
    ExperienceLearner,
)
from core.learning.experience_lesson_adapter import (
    ExperienceLessonAdapter,
)
from core.learning.learning_artifacts import (
    ExperienceRecord,
    OutcomeRecord,
)


class PostPromotionOutcomeService:
    """Record governed post-promotion outcomes as learning evidence."""

    VALID_STATUSES = {
        "success",
        "failure",
        "partial",
        "neutral",
        "unknown",
    }

    def __init__(
        self,
        memory_hub,
        experience_learner=None,
        experience_evaluator=None,
        experience_lesson_adapter=None,
    ):
        if memory_hub is None:
            raise ValueError("memory_hub is required")

        self._memory_hub = memory_hub
        self._experience_learner = (
            experience_learner
            if experience_learner is not None
            else ExperienceLearner()
        )
        self._experience_evaluator = (
            experience_evaluator
            if experience_evaluator is not None
            else ExperienceArtifactEvaluator()
        )
        self._experience_lesson_adapter = (
            experience_lesson_adapter
            if experience_lesson_adapter is not None
            else ExperienceLessonAdapter()
        )

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _normalize_ids(values):
        if values is None:
            return []

        return [
            str(value).strip()
            for value in values
            if str(value).strip()
        ]

    def record_outcome(
        self,
        *,
        candidate_id,
        proposal_id,
        status,
        goal_satisfied,
        summary,
        experiment_id=None,
        failure_reason=None,
        evidence_ids=None,
        quality_score=None,
        confidence_score=None,
        actions=None,
        tools=None,
        observations=None,
        execution_trace_ids=None,
        existing_experiences=None,
        task_class="post_promotion_upgrade",
        target_file=None,
        promotion_status="promoted",
        verification_id=None,
        promotion_provenance=None,
    ):
        """Record one post-promotion observation.

        This method:
            1. validates the observed outcome;
            2. creates canonical OutcomeRecord;
            3. creates canonical ExperienceRecord;
            4. optionally incorporates the experience into the existing
               ExperienceLearner pipeline;
            5. stages a resulting experience_lesson through MemoryHub
               only when the learner has sufficient evidence.

        It never:
            - approves learning;
            - approves proposals;
            - executes proposals;
            - requests rollback;
            - performs rollback;
            - triggers another upgrade.
        """

        experiment_id = (
            None
            if experiment_id is None
            else str(experiment_id).strip()
        )
        verification_id = (
            None
            if verification_id is None
            else str(verification_id).strip()
        )
        candidate_id = str(candidate_id).strip()
        proposal_id = str(proposal_id).strip()
        status = str(status).strip().lower()

        if not experiment_id and not verification_id:
            raise ValueError(
                "experiment_id or verification_id must be provided"
            )

        if not candidate_id:
            raise ValueError("candidate_id must be non-empty")

        if not proposal_id:
            raise ValueError("proposal_id must be non-empty")

        if verification_id is not None and not verification_id:
            raise ValueError("verification_id must be non-empty")

        normalized_promotion_provenance = (
            dict(promotion_provenance)
            if isinstance(promotion_provenance, dict)
            else {}
        )

        if status not in self.VALID_STATUSES:
            raise ValueError(
                f"unsupported outcome status: {status}"
            )

        if not str(summary).strip():
            raise ValueError("summary must be non-empty")

        timestamp = self._utc_now()

        if experiment_id:
            outcome_id = (
                f"post-promotion-outcome:"
                f"{experiment_id}:"
                f"{uuid4().hex}"
            )
        else:
            outcome_id = (
                f"post-promotion-outcome:"
                f"{uuid4().hex}"
            )

        normalized_evidence_ids = self._normalize_ids(
            evidence_ids
        )

        normalized_actions = self._normalize_ids(actions)
        normalized_tools = self._normalize_ids(tools)
        normalized_observations = self._normalize_ids(
            observations
        )
        normalized_trace_ids = self._normalize_ids(
            execution_trace_ids
        )

        outcome = OutcomeRecord(
            outcome_id=outcome_id,
            status=status,
            goal_satisfied=bool(goal_satisfied),
            summary=str(summary).strip(),
            failure_reason=(
                None
                if failure_reason is None
                else str(failure_reason).strip()
            ),
            evidence_ids=normalized_evidence_ids,
            quality_score=quality_score,
            confidence_score=confidence_score,
            created_at=timestamp,
        )

        if experiment_id:
            experience_id = (
                f"post-promotion-experience:"
                f"{experiment_id}:"
                f"{uuid4().hex}"
            )
        else:
            experience_id = (
                f"post-promotion-experience:"
                f"{uuid4().hex}"
            )

        experience = ExperienceRecord(
            experience_id=experience_id,
            task_id=(
                f"promotion:{experiment_id}"
                if experiment_id
                else f"promotion:candidate:{candidate_id}"
            ),
            goal=(
                "Observe the governed outcome of a promoted "
                "self-improvement candidate."
            ),
            context={
                "task_class": task_class,
                "experiment_id": experiment_id,
                "candidate_id": candidate_id,
                "proposal_id": proposal_id,
                "verification_id": verification_id,
                "target_file": target_file,
                "promotion_status": promotion_status,
                "promotion_provenance": (
                    normalized_promotion_provenance
                    if normalized_promotion_provenance
                    else None
                ),
            },
            state={
                "phase": "post_promotion_monitoring",
                "outcome_status": status,
            },
            actions=normalized_actions,
            tools=normalized_tools,
            retrieved_memory_ids=[],
            selected_artifact_ids=[],
            outcome=outcome,
            observations=normalized_observations,
            execution_trace_ids=normalized_trace_ids,
            environment_fingerprint={
                "phase": "post_promotion_monitoring",
                "experiment_id": experiment_id,
                "verification_id": verification_id,
            },
            created_at=timestamp,
        )

        experiences = list(existing_experiences or [])
        experiences.append(experience)

        candidate = None
        evaluation = None
        staged = False

        # ExperienceLearner can build an artifact from two experiences,
        # but ExperienceLessonAdapter deliberately requires three
        # supporting experiences before a reusable lesson exists.
        #
        # IMP-024 must honor the strictest existing downstream
        # governance threshold rather than weakening that contract.
        minimum_lesson_experiences = max(
            2,
            int(
                self._experience_lesson_adapter
                .minimum_sample_size
            ),
        )

        if len(experiences) >= minimum_lesson_experiences:
            artifact = self._experience_learner.build_candidate(
                experiences,
                artifact_id=(
                    f"post-promotion-artifact:"
                    f"{candidate_id}"
                ),
            )

            if artifact is not None:
                evaluation = (
                    self._experience_evaluator.evaluate(
                        artifact
                    )
                )

                candidate = (
                    self._experience_lesson_adapter
                    .to_experience_lesson(
                        artifact,
                        evaluation,
                    )
                )

                if candidate is not None:
                    candidate = dict(candidate)

                    candidate["post_promotion"] = {
                        "experiment_id": experiment_id,
                        "candidate_id": candidate_id,
                        "proposal_id": proposal_id,
                        "verification_id": verification_id,
                        "target_file": target_file,
                        "promotion_status": promotion_status,
                        "latest_outcome_id": outcome_id,
                        "latest_experience_id": experience_id,
                        "promotion_status": promotion_status,
                    }

                    # Existing MemoryHub governance boundary.
                    #
                    # MemoryHub deliberately deep-copies the candidate
                    # before forcing its persisted state to pending_review.
                    # Therefore the caller-owned candidate remains
                    # "candidate" unless we explicitly reflect the
                    # successful staging transition in the returned result.
                    staged = bool(
                        self._memory_hub.stage_learning(
                            candidate
                        )
                    )

                    if staged:
                        candidate["status"] = "pending_review"

        return {
            "status": "recorded",
            "outcome": outcome,
            "experience": experience,
            "candidate": candidate,
            "evaluation": evaluation,
            "staged": staged,
            "approval_required": bool(staged),
            "rollback_requested": False,
            "upgrade_requested": False,
        }
