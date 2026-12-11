"""Canonical approved-learning -> improvement proposal lifecycle.

This coordinator owns only the transition from already-approved learning
to reviewable improvement proposals.

Governance boundaries remain separate:

    approved learning
        -> EvolutionEngine
        -> ImprovementProposalStore (pending_review)
        -> explicit proposal approval
        -> LearningUpgradeBridge
        -> SelfUpgradeOrchestrator

This component never approves or executes an improvement proposal.
"""

from __future__ import annotations


class LearningImprovementCoordinator:
    """Stage governed improvement proposals from approved learning."""

    def __init__(
        self,
        evolution_engine,
        memory_hub,
        improvement_proposal_store,
    ):
        if evolution_engine is None:
            raise ValueError("evolution_engine is required")

        if memory_hub is None:
            raise ValueError("memory_hub is required")

        if improvement_proposal_store is None:
            raise ValueError("improvement_proposal_store is required")

        self._evolution_engine = evolution_engine
        self._memory_hub = memory_hub
        self._proposal_store = improvement_proposal_store

    def stage_approved_learning_proposals(self):
        """Create pending-review proposals from approved experience lessons.

        Proposal generation is delegated to the existing EvolutionEngine
        boundary. This method does not approve or execute proposals.
        """

        return self._evolution_engine.stage_approved_learning_proposals(
            self._memory_hub,
            self._proposal_store,
        )
