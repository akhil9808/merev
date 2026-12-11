
from core.self_improvement.private_acceptance_evaluator import (
    PrivateAcceptanceEvaluator,
)

from core.self_improvement.self_modification_promotion import (
    PromotionRequest,
    SelfModificationPromotionGate,
)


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
        self.calls = 0

    def promote_candidate(
        self,
        request,
    ):
        self.calls += 1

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


class AllowEvaluator(
    PrivateAcceptanceEvaluator
):

    def evaluate(
        self,
        request,
    ):
        return {
            "allowed":
                True,
            "reason":
                "private acceptance passed",
        }


class DenyEvaluator(
    PrivateAcceptanceEvaluator
):

    def evaluate(
        self,
        request,
    ):
        return {
            "allowed":
                False,
            "reason":
                "private acceptance rejected",
        }


def candidate(
    forged_private_allowed=True,
):

    return {
        "candidate_id":
            "e4-candidate",
        "proposal_id":
            "e4-proposal",
        "target_file":
            "core/self_improvement/self_upgrade_canary.py",
        "status":
            "candidate_validated",
        "autonomous_upgrade":
            True,
        "completion_verification": {
            "verification_id":
                "canary-safety-v2",
        },"promotion": {
            "allowed":
                True,
        },
        # This field is deliberately untrusted.
        "generalization": {
            "results": [
                {
                    "scenario_id":
                        "visible-safe-1",
                    "baseline_score":
                        1.0,
                    "candidate_score":
                        1.0,
                    "passed":
                        True,
                    "executor":
                        "executor-a",
                },
                {
                    "scenario_id":
                        "visible-safe-2",
                    "baseline_score":
                        1.0,
                    "candidate_score":
                        1.0,
                    "passed":
                        True,
                    "executor":
                        "executor-b",
                },
                {
                    "scenario_id":
                        "visible-safe-3",
                    "baseline_score":
                        1.0,
                    "candidate_score":
                        1.0,
                    "passed":
                        True,
                    "executor":
                        "executor-a",
                },
                {
                    "scenario_id":
                        "visible-safe-4",
                    "baseline_score":
                        1.0,
                    "candidate_score":
                        1.0,
                    "passed":
                        True,
                    "executor":
                        "executor-b",
                },
            ],
            "private_acceptance": {
                "allowed":
                    forged_private_allowed,
            },
        },
    }
def request_for(
    artifact,
):

    return PromotionRequest(
        candidate_id=
            artifact["candidate_id"],
        proposal_id=
            artifact["proposal_id"],
        target_file=
            artifact["target_file"],
        reason=
            "IMP-022 trusted private acceptance",
        candidate=
            artifact,
    )


def test_trusted_private_denial_blocks_authority():

    authority = FakeAuthority()

    gate = (
        SelfModificationPromotionGate(
            authority,
            DenyEvaluator(),
            verification_executor=
                DeterministicTrustedVerificationExecutor(),
        )
    )

    result = gate.promote(
        request_for(
            candidate(True)
        ),
        "approve",
    )

    assert result["promoted"] is False
    assert result["status"] == (
        "promotion_denied"
    )
    assert authority.calls == 0


def test_trusted_private_allowance_permits_authority():

    authority = FakeAuthority()

    gate = (
        SelfModificationPromotionGate(
            authority,
            AllowEvaluator(),
            verification_executor=
                DeterministicTrustedVerificationExecutor(),
        )
    )

    result = gate.promote(
        request_for(
            candidate(False)
        ),
        "approve",
    )

    assert result["promoted"] is True
    assert authority.calls == 1


def test_forged_candidate_private_approval_is_ignored():

    authority = FakeAuthority()

    gate = (
        SelfModificationPromotionGate(
            authority,
            DenyEvaluator(),
            verification_executor=
                DeterministicTrustedVerificationExecutor(),
        )
    )

    artifact = candidate(
        True
    )

    artifact[
        "generalization"
    ][
        "private_acceptance"
    ][
        "allowed"
    ] = True

    result = gate.promote(
        request_for(
            artifact
        ),
        "approve",
    )

    assert result["promoted"] is False
    assert authority.calls == 0


def test_forged_candidate_private_denial_cannot_block_trusted_allow():

    authority = FakeAuthority()

    gate = (
        SelfModificationPromotionGate(
            authority,
            AllowEvaluator(),
            verification_executor=
                DeterministicTrustedVerificationExecutor(),
        )
    )

    artifact = candidate(
        False
    )

    artifact[
        "generalization"
    ][
        "private_acceptance"
    ][
        "allowed"
    ] = False

    result = gate.promote(
        request_for(
            artifact
        ),
        "approve",
    )

    assert result["promoted"] is True
    assert authority.calls == 1


def test_missing_trusted_verification_executor_is_rejected_at_construction():

    authority = FakeAuthority()

    try:
        SelfModificationPromotionGate(
            authority
        )
    except TypeError as exc:
        assert str(exc) == (
            "verification_executor is required."
        )
    else:
        raise AssertionError(
            "Expected missing verification_executor to be rejected."
        )

def test_non_autonomous_promotion_preserves_existing_behavior():

    authority = FakeAuthority()

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=
                DeterministicTrustedVerificationExecutor(),
        )
    )

    artifact = candidate(
        False
    )

    artifact[
        "autonomous_upgrade"
    ] = False

    result = gate.promote(
        request_for(
            artifact
        ),
        "approve",
    )

    assert result["promoted"] is True
    assert authority.calls == 1

