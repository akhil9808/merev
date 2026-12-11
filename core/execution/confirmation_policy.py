"""
Nexora MARK-021-B2 — Confirmation Policy.

Deterministic policy for deciding whether an action requires human
confirmation before execution.

This module does NOT:
- authorize an action;
- execute an action;
- grant permissions;
- revoke permissions;
- select tools;
- perform rollback;
- create a second permission system.

PermissionManager remains the authorization authority.

ConfirmationPolicy answers only:

    "Must Nexora ask the human before attempting this action?"
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


CONFIRMATION_POLICY_VERSION = "MARK-021-B2.1"


@dataclass(frozen=True)
class ConfirmationDecision:
    """Immutable confirmation-policy decision."""

    decision: str
    reason: str
    risk_class: str
    policy_version: str = CONFIRMATION_POLICY_VERSION

    def as_dict(self) -> dict[str, str]:
        return {
            "decision": self.decision,
            "reason": self.reason,
            "risk_class": self.risk_class,
            "policy_version": self.policy_version,
        }


class ConfirmationPolicy:
    """
    Deterministic confirmation policy.

    Decisions:

    - "proceed"         action may continue without a confirmation prompt
    - "confirm"         human confirmation is required
    - "never_auto"      action must never be silently auto-confirmed

    A "proceed" decision does NOT mean the action is authorized.
    PermissionManager still decides authorization.
    """

    DEFAULT_CONFIRM_CAPABILITIES = frozenset(
        {
            "file_delete",
            "patch_apply",
            "runtime_control",
            "shell",
            "messaging",
        }
    )

    DEFAULT_HIGH_RISK_CAPABILITIES = frozenset(
        {
            "file_delete",
            "patch_apply",
            "runtime_control",
        }
    )

    DEFAULT_IRREVERSIBLE_CAPABILITIES = frozenset(
        {
            "file_delete",
            "patch_apply",
        }
    )

    def __init__(
        self,
        *,
        confirm_capabilities=None,
        high_risk_capabilities=None,
        irreversible_capabilities=None,
    ) -> None:
        self.confirm_capabilities = frozenset(
            confirm_capabilities
            if confirm_capabilities is not None
            else self.DEFAULT_CONFIRM_CAPABILITIES
        )

        self.high_risk_capabilities = frozenset(
            high_risk_capabilities
            if high_risk_capabilities is not None
            else self.DEFAULT_HIGH_RISK_CAPABILITIES
        )

        self.irreversible_capabilities = frozenset(
            irreversible_capabilities
            if irreversible_capabilities is not None
            else self.DEFAULT_IRREVERSIBLE_CAPABILITIES
        )

    def evaluate(
        self,
        action: Any = None,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> ConfirmationDecision:
        """
        Evaluate confirmation requirements using action metadata.

        `action` may be an ActionIdentity-like object exposing
        capability_type/reversible/confirmation_required.

        `metadata` may supply the same fields.

        Explicit confirmation_required=True always requires confirmation.
        Explicit confirmation_required=False does not override a
        high-risk/irreversible policy requirement.
        """

        values = dict(metadata or {})

        capability = self._read(
            action,
            "capability_type",
        )

        if not capability:
            capability = self._clean(
                values.get("capability_type")
            )

        reversible = self._read(
            action,
            "reversible",
        )

        if reversible is None:
            reversible = self._optional_bool(
                values.get("reversible")
            )

        explicit_confirmation = self._read(
            action,
            "confirmation_required",
        )

        if explicit_confirmation is None:
            explicit_confirmation = self._optional_bool(
                values.get("confirmation_required")
            )

        capability = capability or ""

        if explicit_confirmation is True:
            return ConfirmationDecision(
                decision="confirm",
                reason="Action explicitly requires human confirmation.",
                risk_class="explicit",
            )

        if capability in self.high_risk_capabilities:
            return ConfirmationDecision(
                decision="never_auto",
                reason=(
                    f"Capability '{capability}' is classified as high risk "
                    "and cannot be silently auto-confirmed."
                ),
                risk_class="high",
            )

        if capability in self.irreversible_capabilities:
            return ConfirmationDecision(
                decision="confirm",
                reason=(
                    f"Capability '{capability}' may have irreversible "
                    "external effects."
                ),
                risk_class="irreversible",
            )

        if capability in self.confirm_capabilities:
            return ConfirmationDecision(
                decision="confirm",
                reason=(
                    f"Capability '{capability}' requires confirmation "
                    "under the default policy."
                ),
                risk_class="elevated",
            )

        if reversible is False:
            return ConfirmationDecision(
                decision="confirm",
                reason=(
                    "Action is explicitly marked non-reversible."
                ),
                risk_class="non_reversible",
            )

        return ConfirmationDecision(
            decision="proceed",
            reason="No confirmation requirement was triggered.",
            risk_class="normal",
        )

    @staticmethod
    def _read(
        action: Any,
        field: str,
    ) -> Any:
        if action is None:
            return None

        return getattr(
            action,
            field,
            None,
        )

    @staticmethod
    def _clean(
        value: Any,
    ) -> str | None:
        if value is None:
            return None

        result = str(value).strip()

        return result or None

    @staticmethod
    def _optional_bool(
        value: Any,
    ) -> bool | None:
        if value is None:
            return None

        if isinstance(value, bool):
            return value

        if isinstance(value, str):
            normalized = value.strip().lower()

            if normalized in {
                "true",
                "1",
                "yes",
            }:
                return True

            if normalized in {
                "false",
                "0",
                "no",
            }:
                return False

        return None