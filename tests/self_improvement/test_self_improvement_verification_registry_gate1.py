import pytest

from core.completion.contracts import CompletionContract
from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)


def _canary_contract() -> CompletionContract:
    return CompletionContract(
        objective="canary safety",
        verification_methods=("deterministic_canary_check",),
        success_criteria=("exists:canary_status_verified",),
        evidence_requirements=("canary_safety_verified",),
    )


def test_registry_resolves_exact_trusted_contract():
    contract = _canary_contract()
    registry = SelfImprovementVerificationRegistry(
        {"canary-safety-v1": contract}
    )

    resolved = registry.resolve("canary-safety-v1")

    assert resolved is contract
    assert resolved.objective == "canary safety"
    assert registry.contains("canary-safety-v1")


def test_unknown_definition_fails_closed():
    registry = SelfImprovementVerificationRegistry(
        {"canary-safety-v1": _canary_contract()}
    )

    with pytest.raises(
        KeyError, match="Unknown self-improvement verification_id"
    ):
        registry.resolve("canary-safety-v999")


def test_registry_has_no_public_mutation_api():
    registry = SelfImprovementVerificationRegistry(
        {"canary-safety-v1": _canary_contract()}
    )

    assert not hasattr(registry, "register")
    assert not hasattr(registry, "replace")
    assert not hasattr(registry, "update")
    assert not hasattr(registry, "delete")


def test_registry_rejects_non_completion_contract():
    with pytest.raises(TypeError, match="CompletionContract"):
        SelfImprovementVerificationRegistry(
            {"canary-safety-v1": object()}
        )


def test_registry_snapshot_is_immutable():
    contract = _canary_contract()
    registry = SelfImprovementVerificationRegistry(
        {"canary-safety-v1": contract}
    )

    with pytest.raises(TypeError):
        registry.snapshot()["attacker-controlled"] = contract


def test_registry_inventory_is_stable_and_sorted():
    registry = SelfImprovementVerificationRegistry(
        {
            "canary-z": _canary_contract(),
            "canary-a": _canary_contract(),
        }
    )

    assert registry.verification_ids() == ("canary-a", "canary-z")
    assert registry.contains("canary-a")
    assert registry.contains("canary-z")
    assert not registry.contains("canary-unknown")


def test_registry_copies_input_mapping():
    contract = _canary_contract()
    definitions = {"canary-safety-v1": contract}
    registry = SelfImprovementVerificationRegistry(definitions)

    definitions["injected-after-construction"] = _canary_contract()

    assert registry.contains("canary-safety-v1")
    assert not registry.contains("injected-after-construction")
    assert registry.verification_ids() == ("canary-safety-v1",)
