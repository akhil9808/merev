"""Runtime bridge between learning-artifact usage and application outcomes.

This module intentionally does NOT:
- retrieve memories
- select strategies
- persist artifacts
- approve artifacts
- execute tools
- mutate MemoryHub

It records artifact usage and applies a later outcome to a canonical
LearningArtifact through LearningArtifact.with_outcome().
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from core.learning.learning_artifacts import (
    ExperienceRecord,
    LearningArtifact,
    MemoryUseRecord,
    OutcomeRecord,
)


@dataclass(frozen=True)
class MemoryUseTracker:
    """Deterministic runtime correlation helper."""

    def record_use(
        self,
        *,
        artifact_id: str,
        experience_id: str | None = None,
        retrieved: bool = False,
        injected: bool = False,
        referenced: bool = False,
        influenced_action: bool = False,
        context_match_score: float | None = None,
        use_id: str,
    ) -> MemoryUseRecord:
        """Create immutable evidence that an artifact was used."""
        return MemoryUseRecord(
            use_id=use_id,
            artifact_id=artifact_id,
            experience_id=experience_id,
            retrieved=retrieved,
            injected=injected,
            referenced=referenced,
            influenced_action=influenced_action,
            context_match_score=context_match_score,
        )

    def attach_experience(
        self,
        memory_use: MemoryUseRecord,
        experience: ExperienceRecord,
    ) -> MemoryUseRecord:
        """Associate an existing use record with its resulting experience."""
        if memory_use.experience_id is not None:
            if memory_use.experience_id != experience.experience_id:
                raise ValueError(
                    "memory use is already associated with a different "
                    "experience"
                )
            return memory_use

        if memory_use.artifact_id not in experience.selected_artifact_ids:
            raise ValueError(
                "artifact_id is not present in experience.selected_artifact_ids"
            )

        return MemoryUseRecord(
            use_id=memory_use.use_id,
            artifact_id=memory_use.artifact_id,
            experience_id=experience.experience_id,
            retrieved=memory_use.retrieved,
            injected=memory_use.injected,
            referenced=memory_use.referenced,
            influenced_action=memory_use.influenced_action,
            context_match_score=memory_use.context_match_score,
            created_at=memory_use.created_at,
        )

    def mark_injected(
        self,
        memory_use: MemoryUseRecord,
    ) -> MemoryUseRecord:
        """Return a new use record proving the artifact was injected.

        Injection is a stronger runtime transition than retrieval, but it
        does not by itself establish action influence.
        """
        return MemoryUseRecord(
            use_id=memory_use.use_id,
            artifact_id=memory_use.artifact_id,
            experience_id=memory_use.experience_id,
            retrieved=memory_use.retrieved,
            injected=True,
            referenced=memory_use.referenced,
            influenced_action=memory_use.influenced_action,
            context_match_score=memory_use.context_match_score,
            created_at=memory_use.created_at,
        )

    def mark_influenced_action(
        self,
        memory_use: MemoryUseRecord,
        experience: ExperienceRecord,
    ) -> MemoryUseRecord:
        """Return a new use record proving selected memory influenced action.

        C-6A boundary:
        - the use must already be attached to this experience;
        - the artifact must be explicitly selected by the experience;
        - retrieval/injection alone is insufficient;
        - the original immutable record is never mutated.
        """
        if memory_use.experience_id is None:
            raise ValueError(
                "memory use must be associated with an experience "
                "before marking action influence"
            )

        if memory_use.experience_id != experience.experience_id:
            raise ValueError(
                "memory use is associated with a different experience"
            )

        if memory_use.artifact_id not in experience.selected_artifact_ids:
            raise ValueError(
                "artifact_id is not present in "
                "experience.selected_artifact_ids"
            )

        return MemoryUseRecord(
            use_id=memory_use.use_id,
            artifact_id=memory_use.artifact_id,
            experience_id=memory_use.experience_id,
            retrieved=memory_use.retrieved,
            injected=memory_use.injected,
            referenced=memory_use.referenced,
            influenced_action=True,
            context_match_score=memory_use.context_match_score,
            created_at=memory_use.created_at,
        )
    def apply_outcome(
        self,
        *,
        artifact: LearningArtifact,
        memory_use: MemoryUseRecord,
        outcome: OutcomeRecord,
    ) -> LearningArtifact:
        """Apply an observed outcome to the artifact used by that experience."""
        if memory_use.artifact_id != artifact.artifact_id:
            raise ValueError(
                "memory use artifact_id does not match LearningArtifact"
            )

        if memory_use.experience_id is None:
            raise ValueError(
                "memory use must be associated with an experience before "
                "applying an outcome"
            )

        return artifact.with_outcome(outcome.status)

    def apply_experience_outcome(
        self,
        *,
        artifact: LearningArtifact,
        memory_use: MemoryUseRecord,
        experience: ExperienceRecord,
    ) -> LearningArtifact:
        """Correlate an artifact use with the outcome of its experience."""
        if memory_use.artifact_id != artifact.artifact_id:
            raise ValueError(
                "memory use artifact_id does not match LearningArtifact"
            )

        if memory_use.experience_id != experience.experience_id:
            raise ValueError(
                "memory use experience_id does not match ExperienceRecord"
            )

        if artifact.artifact_id not in experience.selected_artifact_ids:
            raise ValueError(
                "artifact_id is not present in experience.selected_artifact_ids"
            )

        if experience.outcome is None:
            raise ValueError(
                "experience does not contain an OutcomeRecord"
            )

        return artifact.with_outcome(experience.outcome.status)

    def apply_outcomes(
        self,
        *,
        artifact: LearningArtifact,
        uses: Iterable[MemoryUseRecord],
        experiences: Iterable[ExperienceRecord],
    ) -> LearningArtifact:
        """Apply outcomes for matching artifact uses deterministically.

        Historical evidence is never modified. Only post-creation
        application counters are updated.
        """
        experience_by_id = {
            experience.experience_id: experience
            for experience in experiences
        }

        current = artifact

        for memory_use in uses:
            if memory_use.artifact_id != artifact.artifact_id:
                continue

            if memory_use.experience_id is None:
                continue

            experience = experience_by_id.get(memory_use.experience_id)
            if experience is None or experience.outcome is None:
                continue

            if artifact.artifact_id not in experience.selected_artifact_ids:
                continue

            current = current.with_outcome(
                experience.outcome.status
            )

        return current

