"""Application boundary for explicit learning approval and proposal staging."""

from __future__ import annotations


class LearningApprovalService:
    """Orchestrate explicit learning approval into governed proposals.

    This service does not approve anything implicitly.

    The lifecycle is:

        MemoryHub explicit approval
            -> LearningImprovementCoordinator
            -> EvolutionEngine
            -> ImprovementProposalStore(pending_review)

    Proposal approval and upgrade execution remain separate governance
    boundaries and are never performed here.
    """

    def __init__(
        self,
        memory_hub,
        learning_improvement_coordinator,
    ):
        if memory_hub is None:
            raise ValueError("memory_hub is required")

        if learning_improvement_coordinator is None:
            raise ValueError(
                "learning_improvement_coordinator is required"
            )

        self._memory_hub = memory_hub
        self._learning_improvement_coordinator = (
            learning_improvement_coordinator
        )

    def approve_learning_candidates(
        self,
        candidate_ids,
        min_confidence=70,
    ) -> dict:
        """Approve selected candidates and stage resulting proposals.

        No proposal is generated unless MemoryHub explicitly approves
        at least one requested learning candidate.
        """

        approved = self._memory_hub.approve_learning_candidates(
            candidate_ids,
            min_confidence=min_confidence,
        )

        if not approved:
            return {
                "approved": [],
                "proposals": [],
            }

        proposals = (
            self._learning_improvement_coordinator
            .stage_approved_learning_proposals()
        )

        return {
            "approved": approved,
            "proposals": proposals,
        }
