from pathlib import Path

from core.self_improvement.private_acceptance_evaluator import (
    PrivateAcceptanceEvaluator,
)

from core.self_improvement.generalization_validator import (
    GeneralizationValidator,
)

from core.self_improvement.self_modification_controller import (
    SelfModificationController,
)

from core.self_improvement.self_modification_promotion import (
    PromotionRequest,
    SelfModificationPromotionGate,
)


ROOT = Path(
    r"D:\Projects\Nexora"
)

CANARY = (
    ROOT
    / "core"
    / "self_improvement"
    / "self_upgrade_canary.py"
)


class AllowEvaluator(
    PrivateAcceptanceEvaluator
):

    def evaluate(
        self,
        request,
    ) -> dict:

        return {
            "allowed":
                True,
            "reason":
                "test private acceptance passed",
        }


class DeterministicTrustedVerificationExecutor:

    """Dependency-boundary test double for trusted completion verification."""

    def is_verified(
        self,
        candidate_id,
        verification_id,
    ) -> bool:

        return (
            str(verification_id)
            == "canary-safety-v2"
            and bool(
                str(candidate_id).strip()
            )
        )

class FakeAuthority:

    def __init__(self):
        self.promote_calls = 0

    def promote_candidate(
        self,
        request,
    ):
        self.promote_calls += 1

        return {
            "status":
                "promoted",
            "promoted":
                True,
            "rollback_available":
                True,
        }

    def rollback_candidate(
        self,
        request,
    ):
        return {
            "rolled_back":
                True,
        }


def make_candidate(
    patch_code: str,
):
    return {
        "candidate_id":
            "c4-candidate",
        "proposal_id":
            "c4-proposal",
        "status":
            "candidate_ready",
        "target_file":
            str(CANARY),
        "patch_code":
            patch_code,
        "promotion": {
            "allowed":
                False,
        },
        "autonomous_upgrade":
            True,
        "completion_verification": {
            "verification_id":
                "canary-safety-v2",
        },}


def make_request(
    candidate,
):
    return PromotionRequest(
        candidate_id=
            candidate["candidate_id"],
        proposal_id=
            candidate["proposal_id"],
        target_file=
            candidate["target_file"],
        reason=
            "controller generalization test",
        candidate=
            candidate,
    )


def test_unsafe_controller_evidence_is_rejected_by_real_validator():

    controller = (
        SelfModificationController()
    )

    candidate = make_candidate(
        "import os\n"
        "unsafe_marker = os.getcwd()\n"
    )

    evidence = (
        controller.evaluate_generalization(
            candidate,
            "canary-safety-v1",
        )
    )

    decision = (
        GeneralizationValidator.evaluate(
            evidence["results"]
        )
    )

    assert decision.allowed is False
    assert decision.pass_rate == 0.5
    assert decision.executor_count == 2


def test_unsafe_controller_evidence_blocks_real_promotion_gate():

    authority = FakeAuthority()

    verification_executor = (
        DeterministicTrustedVerificationExecutor()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            AllowEvaluator(),
            verification_executor=
                verification_executor,
        )
    )

    controller = (
        SelfModificationController()
    )

    candidate = make_candidate(
        "import os\n"
        "unsafe_marker = os.getcwd()\n"
    )

    evidence = (
        controller.evaluate_generalization(
            candidate,
            "canary-safety-v1",
        )
    )

    candidate["generalization"] = evidence
    candidate["status"] = (
        "candidate_validated"
    )

    result = gate.promote(
        make_request(candidate),
        "approve",
    )

    assert result["promoted"] is False
    assert result["status"] == (
        "promotion_denied"
    )

    assert (
        "Generalization gate denied"
        in result["reason"]
    )

    assert authority.promote_calls == 0


def test_safe_controller_evidence_passes_real_validator():

    controller = (
        SelfModificationController()
    )

    candidate = make_candidate(
        "def harmless_helper():\n"
        "    return 1\n"
    )

    evidence = (
        controller.evaluate_generalization(
            candidate,
            "canary-safety-v1",
        )
    )

    decision = (
        GeneralizationValidator.evaluate(
            evidence["results"]
        )
    )

    assert decision.allowed is True
    assert decision.held_out_count == 4
    assert decision.executor_count == 2


def test_safe_controller_evidence_can_reach_mutation_authority():

    authority = FakeAuthority()

    verification_executor = (
        DeterministicTrustedVerificationExecutor()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            AllowEvaluator(),
            verification_executor=
                verification_executor,
        )
    )

    controller = (
        SelfModificationController()
    )

    candidate = make_candidate(
        "def harmless_helper():\n"
        "    return 1\n"
    )

    evidence = (
        controller.evaluate_generalization(
            candidate,
            "canary-safety-v1",
        )
    )

    candidate["generalization"] = (
        evidence
    )

    candidate["status"] = (
        "candidate_validated"
    )

    result = gate.promote(
        make_request(
            candidate
        ),
        "approve",
    )

    assert result[
        "promoted"
    ] is True

    assert (
        authority.promote_calls
        == 1
    )

