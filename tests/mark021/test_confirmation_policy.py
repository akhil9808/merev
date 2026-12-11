from types import SimpleNamespace

from core.execution.confirmation_policy import (
    CONFIRMATION_POLICY_VERSION,
    ConfirmationPolicy,
)


def test_policy_version():
    assert CONFIRMATION_POLICY_VERSION == "MARK-021-B2.1"


def test_normal_action_can_proceed():
    policy = ConfirmationPolicy()

    action = SimpleNamespace(
        capability_type="file_read",
        reversible=True,
        confirmation_required=None,
    )

    decision = policy.evaluate(action)

    assert decision.decision == "proceed"
    assert decision.risk_class == "normal"


def test_explicit_confirmation_required():
    policy = ConfirmationPolicy()

    action = SimpleNamespace(
        capability_type="browser_control",
        reversible=True,
        confirmation_required=True,
    )

    decision = policy.evaluate(action)

    assert decision.decision == "confirm"
    assert decision.risk_class == "explicit"


def test_high_risk_action_is_never_auto_confirmed():
    policy = ConfirmationPolicy()

    action = SimpleNamespace(
        capability_type="patch_apply",
        reversible=True,
        confirmation_required=False,
    )

    decision = policy.evaluate(action)

    assert decision.decision == "never_auto"
    assert decision.risk_class == "high"


def test_runtime_control_requires_strict_policy():
    policy = ConfirmationPolicy()

    action = SimpleNamespace(
        capability_type="runtime_control",
        reversible=True,
        confirmation_required=None,
    )

    decision = policy.evaluate(action)

    assert decision.decision == "never_auto"
    assert decision.risk_class == "high"


def test_file_delete_requires_confirmation():
    policy = ConfirmationPolicy()

    action = SimpleNamespace(
        capability_type="file_delete",
        reversible=True,
        confirmation_required=None,
    )

    decision = policy.evaluate(action)

    assert decision.decision == "never_auto"
    assert decision.risk_class == "high"


def test_messaging_requires_confirmation():
    policy = ConfirmationPolicy()

    action = SimpleNamespace(
        capability_type="messaging",
        reversible=True,
        confirmation_required=None,
    )

    decision = policy.evaluate(action)

    assert decision.decision == "confirm"
    assert decision.risk_class == "elevated"


def test_non_reversible_action_requires_confirmation():
    policy = ConfirmationPolicy()

    action = SimpleNamespace(
        capability_type="custom_action",
        reversible=False,
        confirmation_required=None,
    )

    decision = policy.evaluate(action)

    assert decision.decision == "confirm"
    assert decision.risk_class == "non_reversible"


def test_metadata_can_drive_policy_without_action_object():
    policy = ConfirmationPolicy()

    decision = policy.evaluate(
        metadata={
            "capability_type": "shell",
            "reversible": True,
        }
    )

    assert decision.decision == "confirm"
    assert decision.risk_class == "elevated"


def test_explicit_false_does_not_bypass_high_risk_policy():
    policy = ConfirmationPolicy()

    decision = policy.evaluate(
        metadata={
            "capability_type": "patch_apply",
            "confirmation_required": False,
        }
    )

    assert decision.decision == "never_auto"


def test_missing_capability_defaults_to_proceed():
    policy = ConfirmationPolicy()

    decision = policy.evaluate(
        metadata={
            "reversible": True,
        }
    )

    assert decision.decision == "proceed"


def test_decision_is_serializable():
    policy = ConfirmationPolicy()

    decision = policy.evaluate(
        metadata={
            "capability_type": "messaging",
        }
    )

    payload = decision.as_dict()

    assert payload["policy_version"] == "MARK-021-B2.1"
    assert payload["decision"] == "confirm"
    assert payload["risk_class"] == "elevated"


def test_custom_policy_can_be_defined():
    policy = ConfirmationPolicy(
        confirm_capabilities={"custom_external"},
        high_risk_capabilities={"custom_danger"},
        irreversible_capabilities={"custom_irreversible"},
    )

    confirm = policy.evaluate(
        metadata={
            "capability_type": "custom_external",
        }
    )

    danger = policy.evaluate(
        metadata={
            "capability_type": "custom_danger",
        }
    )

    assert confirm.decision == "confirm"
    assert danger.decision == "never_auto"