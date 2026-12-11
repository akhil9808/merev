from __future__ import annotations


class LearningUpgradeBridge:
    """
    Bridge approved learning/proposals into the already-governed
    SelfUpgradeOrchestrator.

    This component does not invent authority, alter policy, or
    perform source mutation itself.
    """

    def __init__(
        self,
        proposal_store,
        upgrade_orchestrator,
        validation_command_provider=None,
    ) -> None:

        self._proposal_store = (
            proposal_store
        )

        self._upgrade_orchestrator = (
            upgrade_orchestrator
        )


        self._validation_command_provider = (
            validation_command_provider
        )
    def list_approved_proposals(
        self,
    ) -> list[dict]:

        proposals = (
            self._proposal_store.list()
        )

        return [
            dict(proposal)
            for proposal in proposals
            if proposal.get(
                "status"
            ) == "approved"
        ]

    def execute_proposal(
        self,
        proposal: dict,
        test_command: list[str] | None = None,
        reason: str = "",
        benchmark_id: str = "canary-basic-v1",
    ) -> dict:

        if not isinstance(
            proposal,
            dict,
        ):
            raise TypeError(
                "proposal must be a dict"
            )

        if proposal.get(
            "status"
        ) != "approved":
            return {
                "status":
                    "proposal_not_approved",
                "allowed":
                    False,
                "reason":
                    "proposal must be approved",
            }

        if test_command is None:
            if self._validation_command_provider is None:
                return {
                    "status":
                        "validation_command_unavailable",
                    "allowed":
                        False,
                    "reason":
                        "no validation command provider configured",
                }

            test_command = (
                self._validation_command_provider.resolve(
                    proposal.get("target_file", "")
                )
            )

            if test_command is None:
                return {
                    "status":
                        "validation_command_unavailable",
                    "allowed":
                        False,
                    "reason":
                        "no governed validation command registered "
                        "for proposal target",
                }

        return (
            self._upgrade_orchestrator
            .execute_governed_upgrade(
                proposal,
                test_command,
                reason,
                benchmark_id=benchmark_id,
            )
        )
    def execute_first_eligible(
        self,
        test_command: list[str],
        reason: str = "",
        benchmark_id: str = "canary-basic-v1",
    ) -> dict:

        approved = (
            self.list_approved_proposals()
        )

        for proposal in approved:

            eligibility = (
                self._upgrade_orchestrator
                .autonomous_eligibility(
                    proposal
                )
            )

            if eligibility.get(
                "allowed"
            ):

                result = (
                    self.execute_proposal(
                        proposal,
                        test_command,
                        reason
                        or "eligible approved proposal",
                        benchmark_id=benchmark_id,
                    )
                )

                result[
                    "proposal_id"
                ] = proposal.get(
                    "proposal_id"
                )

                return result

        return {
            "status":
                "no_eligible_proposal",
            "allowed":
                False,
            "reason":
                "no approved proposal passed autonomous eligibility",
        }

