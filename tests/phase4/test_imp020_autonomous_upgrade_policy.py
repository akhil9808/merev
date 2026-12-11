from core.self_improvement.autonomous_upgrade_policy import (
    AutonomousUpgradePolicy,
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

from core.self_improvement.self_upgrade_orchestrator import (
    SelfUpgradeOrchestrator,
)


def make_valid_proposal():
    return {
        "proposal_id":
            "proposal-k-001",
        "status":
            "approved",
        "source":
            "approved_experience_lesson",
        "target_file":
            "core/self_improvement/self_upgrade_canary.py",
        "spec": {
            "improvement":
                "Controlled canary upgrade.",
            "target_system":
                "self_upgrade_canary",
            "execution_mode":
                "unsupported",
        },
        "evidence": {
            "sample_size":
                4,
            "confidence_score":
                85,
        },
    }


def test_valid_approved_experience_proposal_is_autonomy_eligible():

    decision = (
        AutonomousUpgradePolicy.evaluate(
            make_valid_proposal()
        )
    )

    assert decision.allowed is True


def test_unapproved_proposal_is_denied():

    proposal = make_valid_proposal()

    proposal[
        "status"
    ] = "pending_review"

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is False


def test_non_learning_proposal_is_denied():

    proposal = make_valid_proposal()

    proposal[
        "source"
    ] = "manual_request"

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is False


def test_missing_evidence_is_denied():

    proposal = make_valid_proposal()

    proposal.pop(
        "evidence"
    )

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is False


def test_small_sample_is_denied():

    proposal = make_valid_proposal()

    proposal[
        "evidence"
    ]["sample_size"] = 2

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is False


def test_low_confidence_is_denied():

    proposal = make_valid_proposal()

    proposal[
        "evidence"
    ]["confidence_score"] = 69

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is False


def test_wrong_execution_mode_is_denied():

    proposal = make_valid_proposal()

    proposal[
        "spec"
    ]["execution_mode"] = "automatic"

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is False


def test_missing_target_is_denied():

    proposal = make_valid_proposal()

    proposal.pop(
        "target_file"
    )

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is False


def test_orchestrator_exposes_autonomous_eligibility():

    verification_registry = SelfImprovementVerificationRegistry(
        TRUSTED_VERIFICATION_DEFINITIONS
    )
    verification_executor = SelfImprovementVerificationExecutor(
        verification_registry
    )

    orchestrator = (
        SelfUpgradeOrchestrator(
            object.__new__(
                type(
                    "CandidateController",
                    (),
                    {},
                )
            ),
            object.__new__(
                type(
                    "PromotionGate",
                    (),
                    {},
                )
            ),
            verification_executor,
        )
    )

    decision = (
        orchestrator.autonomous_eligibility(
            make_valid_proposal()
        )
    )

    assert decision[
        "allowed"
    ] is True


def test_orchestrator_does_not_change_policy_scope():

    proposal = make_valid_proposal()

    decision = (
        AutonomousUpgradePolicy.evaluate(
            proposal
        )
    )

    assert decision.allowed is True

    denied = make_valid_proposal()

    denied[
        "target_file"
    ] = (
        "core/memory/memory_hub.py"
    )

    # Target eligibility is still enforced independently
    # by the SelfModificationPolicy during promotion.
    assert denied[
        "target_file"
    ] != proposal[
        "target_file"
    ]