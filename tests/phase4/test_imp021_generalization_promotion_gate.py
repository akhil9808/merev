from core.self_improvement.private_acceptance_evaluator import (
    PrivateAcceptanceEvaluator,
)

from core.self_improvement.generalization_validator import (
    GeneralizationValidator,
)

from core.self_improvement.self_modification_promotion import (
    PromotionRequest,
    SelfModificationPromotionGate,
)

from core.self_improvement.self_improvement_verification_executor import (
    SelfImprovementVerificationExecutor,
)

from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)

from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)


class DeterministicTrustedVerificationExecutor:

    def __init__(self, verified=True):
        self.verified = verified

    def verify_candidate(
        self,
        proposal,
        workspace,
        execution_id,
    ):
        return {
            "verification_id":
                proposal.get(
                    "verification_id"
                ),
            "status":
                "verified"
                if self.verified
                else "verification_failed",
            "verified":
                self.verified,
            "decision": {
                "allowed":
                    self.verified,
                "reason":
                    (
                        "deterministic trusted verification passed"
                        if self.verified
                        else "deterministic trusted verification failed"
                    ),
            },
        }

    def is_verified(
        self,
        candidate_id,
        verification_id,
    ):
        return self.verified


class AllowPrivateEvaluator(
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


def passing_results():

    return [
        {
            "scenario_id":
                "s1",
            "baseline_score":
                0.50,
            "candidate_score":
                0.60,
            "passed":
                True,
            "executor":
                "a",
        },
        {
            "scenario_id":
                "s2",
            "baseline_score":
                0.50,
            "candidate_score":
                0.60,
            "passed":
                True,
            "executor":
                "b",
        },
        {
            "scenario_id":
                "s3",
            "baseline_score":
                0.50,
            "candidate_score":
                0.55,
            "passed":
                True,
            "executor":
                "a",
        },
    ]


def failing_results():

    return [
        {
            "scenario_id":
                "s1",
            "baseline_score":
                0.50,
            "candidate_score":
                0.80,
            "passed":
                True,
            "executor":
                "a",
        },
        {
            "scenario_id":
                "s2",
            "baseline_score":
                0.50,
            "candidate_score":
                0.80,
            "passed":
                True,
            "executor":
                "b",
        },
        {
            "scenario_id":
                "s3",
            "baseline_score":
                0.50,
            "candidate_score":
                0.40,
            "passed":
                False,
            "executor":
                "a",
        },
        {
            "scenario_id":
                "s4",
            "baseline_score":
                0.50,
            "candidate_score":
                0.40,
            "passed":
                False,
            "executor":
                "b",
        },
    ]


def make_verification_executor():
    return DeterministicTrustedVerificationExecutor()



def make_request(
    autonomous=False,
    generalization=None,
):

    candidate = {
        "candidate_id":
            "candidate-c3",
        "proposal_id":
            "proposal-c3",
        "completion_verification": {
            "verification_id":
                "canary-safety-v2",
        },
        "target_file":
            "core/self_improvement/self_upgrade_canary.py",
        "status":
            "candidate_validated",
    }

    if autonomous:
        candidate[
            "autonomous_upgrade"
        ] = True

    if generalization is not None:
        candidate[
            "generalization"
        ] = {
            "results":
                generalization
        }

    return PromotionRequest(
        candidate_id=
            candidate["candidate_id"],
        proposal_id=
            candidate["proposal_id"],
        target_file=
            candidate["target_file"],
        reason=
            "test",
        candidate=
            candidate,
    )


def test_autonomous_without_generalization_is_denied():

    authority = FakeAuthority()

    verification_executor = make_verification_executor()

    gate = SelfModificationPromotionGate(
        authority,
        verification_executor=verification_executor,
    )

    result = gate.promote(
        make_request(
            autonomous=True
        ),
        "approve",
    )

    assert result[
        "promoted"
    ] is False

    assert (
        result["status"]
        == "promotion_denied"
    )

    assert authority.promote_calls == 0


def test_autonomous_with_invalid_generalization_is_denied():

    authority = FakeAuthority()

    verification_executor = make_verification_executor()

    gate = SelfModificationPromotionGate(
        authority,
        verification_executor=verification_executor,
    )

    result = gate.promote(
        make_request(
            autonomous=True,
            generalization=failing_results(),
        ),
        "approve",
    )

    assert result[
        "promoted"
    ] is False

    assert (
        "Generalization gate denied"
        in result["reason"]
    )

    assert authority.promote_calls == 0


def test_autonomous_with_valid_generalization_is_promoted():

    authority = FakeAuthority()

    verification_executor = make_verification_executor()

    gate = SelfModificationPromotionGate(
        authority,
        AllowPrivateEvaluator(),
        verification_executor=verification_executor,
    )

    result = gate.promote(
        make_request(
            autonomous=True,
            generalization=passing_results(),
        ),
        "approve",
    )

    assert result[
        "promoted"
    ] is True

    assert authority.promote_calls == 1


def test_existing_non_autonomous_promotion_contract_remains_compatible():

    authority = FakeAuthority()

    verification_executor = make_verification_executor()

    gate = SelfModificationPromotionGate(
        authority,
        verification_executor=verification_executor,
    )

    result = gate.promote(
        make_request(
            autonomous=False
        ),
        "approve",
    )

    assert result[
        "promoted"
    ] is True

    assert authority.promote_calls == 1


def test_invalid_authorization_still_denies_before_generalization():

    authority = FakeAuthority()

    verification_executor = make_verification_executor()

    gate = SelfModificationPromotionGate(
        authority,
        verification_executor=verification_executor,
    )

    result = gate.promote(
        make_request(
            autonomous=True
        ),
        "reject",
    )

    assert result[
        "promoted"
    ] is False

    assert authority.promote_calls == 0


def test_generalization_validator_and_gate_agree():

    decision = (
        GeneralizationValidator.evaluate(
            passing_results()
        )
    )

    assert decision.allowed is True


def test_generalization_failure_never_reaches_mutation_authority():

    authority = FakeAuthority()

    verification_executor = make_verification_executor()

    gate = SelfModificationPromotionGate(
        authority,
        verification_executor=verification_executor,
    )

    result = gate.promote(
        make_request(
            autonomous=True,
            generalization=failing_results(),
        ),
        "approve",
    )

    assert result[
        "promoted"
    ] is False

    assert authority.promote_calls == 0
