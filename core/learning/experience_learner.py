from __future__ import annotations

from collections import Counter
from typing import Iterable

from core.learning.learning_artifacts import (
    ExperienceRecord,
    LearningArtifact,
)


class ExperienceLearner:
    """
    Deterministic experience -> LearningArtifact candidate builder.

    This component does not persist, approve, execute, or mutate.
    """

    MIN_EXPERIENCES = 2

    def build_candidate(
        self,
        experiences: Iterable[ExperienceRecord],
        *,
        artifact_id: str,
    ) -> LearningArtifact | None:

        records = tuple(
            item
            for item in (experiences or ())
            if isinstance(item, ExperienceRecord)
        )

        if len(records) < self.MIN_EXPERIENCES:
            return None

        groups: dict[str, list[ExperienceRecord]] = {}

        for experience in records:
            task_class = str(
                experience.context.get(
                    "task_class",
                    experience.goal,
                )
            ).strip().lower()

            groups.setdefault(
                task_class,
                [],
            ).append(experience)

        # Only consider a task class with repeated evidence.
        groups = {
            key: value
            for key, value in groups.items()
            if len(value) >= self.MIN_EXPERIENCES
        }

        if not groups:
            return None

        # Deterministic selection.
        task_class = sorted(
            groups,
            key=lambda key: (
                -len(groups[key]),
                key,
            ),
        )[0]

        group = groups[task_class]

        sequences = [
            experience.actions
            for experience in group
            if experience.actions
        ]

        if len(sequences) < self.MIN_EXPERIENCES:
            return None

        counts = Counter(sequences)

        action_sequence, occurrences = sorted(
            counts.items(),
            key=lambda item: (
                -item[1],
                item[0],
            ),
        )[0]

        if occurrences < self.MIN_EXPERIENCES:
            return None

        matching = [
            experience
            for experience in group
            if experience.actions == action_sequence
        ]

        successful = sum(
            1
            for experience in matching
            if (
                experience.outcome is not None
                and experience.outcome.status == "success"
            )
        )

        failures = sum(
            1
            for experience in matching
            if (
                experience.outcome is not None
                and experience.outcome.status == "failure"
            )
        )

        if successful + failures == 0:
            return None

        evidence = [
            experience
            for experience in matching
            if experience.outcome is not None
        ]

        evidence_ids = tuple(
            experience.outcome.outcome_id
            for experience in evidence
        )

        source_experience_ids = tuple(
            experience.experience_id
            for experience in matching
        )

        success_rate = (
            successful / (successful + failures)
        )

        evidence_factor = min(
            1.0,
            occurrences / 5.0,
        )

        consistency = max(
            success_rate,
            1.0 - success_rate,
        )

        confidence = round(
            min(
                1.0,
                0.5 * evidence_factor
                + 0.5 * consistency,
            ),
            4,
        )

        conditions = set()
        applicability = set()

        for experience in matching:
            raw_conditions = experience.context.get(
                "conditions",
                (),
            )

            if isinstance(
                raw_conditions,
                str,
            ):
                raw_conditions = (
                    raw_conditions,
                )

            for condition in raw_conditions or ():
                value = str(condition).strip()
                if value:
                    conditions.add(value)

            raw_applicability = experience.context.get(
                "applicability",
                (),
            )

            if isinstance(
                raw_applicability,
                str,
            ):
                raw_applicability = (
                    raw_applicability,
                )

            for value in raw_applicability or ():
                normalized = str(value).strip()
                if normalized:
                    applicability.add(
                        normalized
                    )

        failure_warnings = set()

        for experience in matching:
            outcome = experience.outcome

            if (
                outcome is not None
                and outcome.status == "failure"
                and outcome.failure_reason
            ):
                failure_warnings.add(
                    outcome.failure_reason
                )

        return LearningArtifact(
            artifact_id=str(
                artifact_id
            ).strip(),

            artifact_type="strategy",

            principle=(
                "When this task pattern recurs, "
                "reuse the observed action sequence: "
                + " -> ".join(action_sequence)
                + "."
            ),

            strategy=" -> ".join(
                action_sequence
            ),

            task_class=(
                str(
                    group[0].context.get(
                        "task_class"
                    )
                ).strip()
                or None
            ),

            conditions=tuple(
                sorted(conditions)
            ),

            applicability=tuple(
                sorted(applicability)
            ),

            exclusions=(),

            expected_outcome=(
                f"Observed success in "
                f"{successful}/{successful + failures} "
                f"matching experiences "
                f"({success_rate:.2f})."
            ),

            failure_warnings=tuple(
                sorted(failure_warnings)
            ),

            source_experience_ids=(
                source_experience_ids
            ),

            evidence_ids=evidence_ids,

            confidence=confidence,

            # Historical evidence that produced this artifact.
            # These are deliberately separate from post-creation
            # application counters.
            historical_sample_count=(
                successful + failures
            ),

            historical_success_count=successful,

            historical_failure_count=failures,

            utility=success_rate,

            status="candidate",

            metadata={
                "builder": "ExperienceLearner",
                "builder_version": "1.0",
                "evidence_occurrences": occurrences,
                "successful_experiences": successful,
                "failed_experiences": failures,
            },
        )


__all__ = [
    "ExperienceLearner",
]
