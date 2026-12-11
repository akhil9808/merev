"""Application boundary for explicit proposal approval and execution."""

from __future__ import annotations


class ProposalExecutionService:
    """Coordinate explicit proposal approval and governed execution.

    This service does not implement self-improvement policy.

    Approval remains owned by ImprovementProposalStore, including
    trusted verification binding.

    Execution remains owned by LearningUpgradeBridge, which delegates
    to the governed SelfUpgradeOrchestrator and its existing
    verification, generalization, promotion, and mutation controls.

    Approval never implies execution.
    """

    def __init__(
        self,
        proposal_store,
        learning_upgrade_bridge,
    ):
        if proposal_store is None:
            raise ValueError("proposal_store is required")

        if learning_upgrade_bridge is None:
            raise ValueError(
                "learning_upgrade_bridge is required"
            )

        self._proposal_store = proposal_store
        self._learning_upgrade_bridge = learning_upgrade_bridge

    def approve_proposal(
        self,
        proposal_id: str,
        reason: str = "",
        target_file: str | None = None,
        verification_id: str | None = None,
    ) -> dict | None:
        """Explicitly approve one proposal.

        The underlying proposal store remains the authority for:
        - proposal existence
        - target-file policy
        - verification binding
        - approval state transition

        This method never executes the proposal.
        """

        normalized_id = str(proposal_id).strip()

        if not normalized_id:
            raise ValueError(
                "proposal_id must be non-empty"
            )

        return self._proposal_store.approve(
            normalized_id,
            reason=reason,
            target_file=target_file,
            verification_id=verification_id,
        )

    def execute_approved_proposal(
        self,
        proposal_id: str,
        test_command: list[str] | None = None,
        reason: str = "",
        benchmark_id: str = "canary-basic-v1",
    ) -> dict:
        """Execute one already-approved proposal through the governed bridge.

        This method never approves a proposal.

        A missing proposal or a non-approved proposal is returned as a
        denied result rather than being promoted into an execution path.
        """

        normalized_id = str(proposal_id).strip()

        if not normalized_id:
            raise ValueError(
                "proposal_id must be non-empty"
            )

        proposal = self._proposal_store.get(
            normalized_id
        )

        if proposal is None:
            return {
                "status": "proposal_not_found",
                "allowed": False,
                "proposal_id": normalized_id,
                "reason": "proposal does not exist",
            }

        if proposal.get("status") != "approved":
            return {
                "status": "proposal_not_approved",
                "allowed": False,
                "proposal_id": normalized_id,
                "reason": "proposal must be approved",
            }

        result = self._learning_upgrade_bridge.execute_proposal(
            proposal,
            test_command=test_command,
            reason=reason,
            benchmark_id=benchmark_id,
        )

        if isinstance(result, dict):
            result.setdefault(
                "proposal_id",
                normalized_id,
            )

        return result
