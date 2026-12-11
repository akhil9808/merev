import pytest

from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)
from core.self_improvement.self_improvement_verification_executor import (
    SelfImprovementVerificationExecutor,
)
from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)

def make_verification_executor():
    registry = SelfImprovementVerificationRegistry(
        TRUSTED_VERIFICATION_DEFINITIONS
    )
    return SelfImprovementVerificationExecutor(
        registry
    )

from core.self_improvement.self_modification_promotion import (
    PromotionRequest,
    SelfModificationPromotionGate,
)


class FakeMutationAuthority:

    def __init__(self):
        self.promotions = []
        self.rollbacks = []

    def promote_candidate(
        self,
        request,
    ):
        self.promotions.append(
            request
        )

        return {
            "candidate_id":
                request.candidate_id,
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
        self.rollbacks.append(
            request
        )

        return {
            "candidate_id":
                request.candidate_id,
            "status":
                "rolled_back",
            "rolled_back":
                True,
        }


def make_candidate(
    status="candidate_validated",
):
    return {
        "candidate_id":
            "candidate-020-g1-001",
        "proposal_id":
            "proposal-020-g1-001",
        "status":
            status,
        "target_file":
            "core/example.py",
        "promotion": {
            "allowed":
                False,
        },
    }


def test_validated_candidate_creates_promotion_request():

    authority = (
        FakeMutationAuthority()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=make_verification_executor(),
        )
    )

    request = gate.request(
        make_candidate(),
        "validated improvement",
    )

    assert isinstance(
        request,
        PromotionRequest,
    )

    assert request.candidate_id == (
        "candidate-020-g1-001"
    )

    assert request.proposal_id == (
        "proposal-020-g1-001"
    )

    assert request.target_file == (
        "core/example.py"
    )


def test_unvalidated_candidate_cannot_request_promotion():

    authority = (
        FakeMutationAuthority()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=make_verification_executor(),
        )
    )

    with pytest.raises(
        ValueError,
        match="candidate_validated",
    ):
        gate.request(
            make_candidate(
                "candidate_ready"
            )
        )


def test_promotion_requires_explicit_authorization():

    authority = (
        FakeMutationAuthority()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=make_verification_executor(),
        )
    )

    request = gate.request(
        make_candidate()
    )

    result = gate.promote(
        request,
        "deny",
    )

    assert result[
        "promoted"
    ] is False

    assert authority.promotions == []


def test_authorized_promotion_uses_injected_authority_only():

    authority = (
        FakeMutationAuthority()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=make_verification_executor(),
        )
    )

    request = gate.request(
        make_candidate()
    )

    result = gate.promote(
        request,
        "approve",
    )

    assert result[
        "promoted"
    ] is True

    assert len(
        authority.promotions
    ) == 1


def test_rollback_uses_injected_authority():

    authority = (
        FakeMutationAuthority()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=make_verification_executor(),
        )
    )

    request = gate.request(
        make_candidate()
    )

    result = gate.rollback(
        request
    )

    assert result[
        "rolled_back"
    ] is True

    assert len(
        authority.rollbacks
    ) == 1


def test_gate_does_not_mutate_candidate():

    authority = (
        FakeMutationAuthority()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=make_verification_executor(),
        )
    )

    candidate = (
        make_candidate()
    )

    before = dict(
        candidate
    )

    gate.request(
        candidate
    )

    assert candidate == before


def test_gate_never_directly_contains_file_mutation():

    authority = (
        FakeMutationAuthority()
    )

    gate = (
        SelfModificationPromotionGate(
            authority,
            verification_executor=make_verification_executor(),
        )
    )

    assert not hasattr(
        gate,
        "write_file",
    )

    assert not hasattr(
        gate,
        "replace_file",
    )

    assert not hasattr(
        gate,
        "copy_file",
    )


def test_invalid_authority_is_rejected():

    with pytest.raises(
        TypeError,
    ):
        SelfModificationPromotionGate(
            object()
        )
