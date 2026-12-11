from __future__ import annotations

from core.self_improvement.autonomous_upgrade_policy import (
    AutonomousUpgradePolicy,
)

from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmarkRegistry,
)


class SelfUpgradeOrchestrator:
    """
    Sequence the governed self-upgrade components.

    This class does not generate source patches or implement
    mutation itself. It delegates those operations to the
    already-governed controller and promotion boundary.
    """

    def __init__(
        self,
        candidate_controller,
        promotion_gate,
        verification_executor,
        post_promotion_outcome_service=None,
    ) -> None:

        if verification_executor is None:
            raise TypeError(
                "verification_executor is required."
            )

        if not hasattr(
            verification_executor,
            "verify_candidate",
        ):
            raise TypeError(
                "verification_executor must expose "
                "verify_candidate()."
            )

        self._candidate_controller = (
            candidate_controller
        )

        self._promotion_gate = (
            promotion_gate
        )

        self._verification_executor = (
            verification_executor
        )

        self._post_promotion_outcome_service = (
            post_promotion_outcome_service
        )

    def prepare(
        self,
        proposal: dict,
    ) -> dict:

        return (
            self._candidate_controller.prepare_candidate(
                proposal
            )
        )

    def evaluate(
        self,
        candidate: dict,
        test_command: list[str],
        workspace: str,
    ) -> dict:

        return (
            self._candidate_controller.evaluate_candidate(
                candidate,
                test_command,
                workspace,
            )
        )

    def request_promotion(
        self,
        candidate: dict,
        reason: str,
    ):

        return (
            self._promotion_gate.request(
                candidate,
                reason,
            )
        )

    def promote(
        self,
        request,
        authorization: str,
    ) -> dict:

        return (
            self._promotion_gate.promote(
                request,
                authorization,
            )
        )

    def rollback(
        self,
        request,
    ) -> dict:

        return (
            self._promotion_gate.rollback(
                request
            )
        )

    def autonomous_eligibility(
        self,
        proposal: dict,
    ) -> dict:

        decision = (
            AutonomousUpgradePolicy.evaluate(
                proposal
            )
        )

        return {
            "allowed":
                decision.allowed,
            "reason":
                decision.reason,
        }

    def execute_governed_upgrade(
        self,
        proposal: dict,
        test_command: list[str],
        reason: str = "",
        benchmark_id: str = "canary-basic-v1",
    ) -> dict:

        decision = (
            AutonomousUpgradePolicy.evaluate(
                proposal
            )
        )

        if not decision.allowed:
            return {
                "status":
                    "autonomous_upgrade_denied",
                "allowed":
                    False,
                "reason":
                    decision.reason,
            }

        candidate = (
            self.prepare(
                proposal
            )
        )

        workspace = (
            self._candidate_controller.create_isolated_snapshot(
                candidate
            )
        )

        evaluation = (
            self.evaluate(
                candidate,
                test_command,
                workspace,
            )
        )

        if evaluation.get(
            "status"
        ) != "candidate_validated":

            return {
                "status":
                    "candidate_failed",
                "allowed":
                    False,
                "reason":
                    "candidate evaluation failed",
                "evaluation":
                    evaluation,
            }

        verification_result = (
            self._verification_executor.verify_candidate(
                proposal,
                workspace,
                execution_id=str(
                    candidate.get("candidate_id", "")
                ),
            )
        )

        if not verification_result.get("verified"):
            return {
                "status":
                    "verification_failed",
                "allowed":
                    False,
                "reason":
                    verification_result.get(
                        "decision",
                        {},
                    ).get(
                        "reason",
                        "objective-bound completion verification failed",
                    ),
                "evaluation":
                    evaluation,
                "verification":
                    verification_result,
            }

        candidate["completion_verification"] = (
            verification_result
        )

        # Independent held-out evaluation is mandatory for the
        # autonomous path. The benchmark definition comes from
        # the system-owned registry; callers cannot provide the
        # scenarios or score parser.
        try:

            HeldOutBenchmarkRegistry.get(
                benchmark_id
            )

            generalization = (
                self._candidate_controller
                .evaluate_generalization(
                    candidate,
                    benchmark_id,
                )
            )

        except Exception as exc:

            return {
                "status":
                    "generalization_failed",
                "allowed":
                    False,
                "reason":
                    (
                        "independent generalization "
                        f"evaluation failed: {exc}"
                    ),
                "evaluation":
                    evaluation,
            }

        candidate[
            "generalization"
        ] = generalization

        authorized_candidate = dict(
            candidate
        )

        # The candidate itself cannot grant promotion.
        # The autonomous policy plus independent generalization
        # evidence are required before the promotion boundary.

        # The autonomous policy grants that authority here.
        authorized_candidate[
            "status"
        ] = "candidate_validated"

        authorized_candidate[
            "autonomous_upgrade"
        ] = True

        authorized_candidate[
            "promotion"
        ] = {
            "allowed":
                True,
        }

        request = (
            self.request_promotion(
                authorized_candidate,
                reason
                or decision.reason,
            )
        )

        # Autonomous validation is complete; promotion awaits human approval.
        return {
            "status": "pending_human_approval",
            "allowed": False,
            "promoted": False,
            "candidate_id": request.candidate_id,
            "proposal_id": request.proposal_id,
            "target_file": request.target_file,
            "reason": (
                "candidate passed autonomous validation; explicit human "
                "approval of this exact candidate is required before promotion"
            ),
            "evaluation": evaluation,
            "verification": verification_result,
            "generalization": generalization,
        }
