from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping, Optional


CONTRACT_VERSION = "MARK-021-B3.1"

VALID_MODES = frozenset(
    {
        "none",
        "automatic",
        "manual",
    }
)


@dataclass(frozen=True)
class CompensationContract:
    """
    Declarative description of how an external side effect
    may be compensated.

    This class does not execute compensation.
    """

    action_id: str
    reversible: bool
    mode: str = "none"

    compensation_capability_type: Optional[str] = None
    compensation_tool_name: Optional[str] = None
    compensation_inputs: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )

    description: str = ""
    reason: str = ""
    confirmation_required: bool = True

    contract_version: str = CONTRACT_VERSION

    def __post_init__(self) -> None:
        action_id = str(self.action_id).strip()
        mode = str(self.mode).strip().lower()

        if not action_id:
            raise ValueError("action_id is required")

        if mode not in VALID_MODES:
            raise ValueError(
                f"Invalid compensation mode: {self.mode!r}"
            )

        if not isinstance(self.reversible, bool):
            raise TypeError("reversible must be a bool")

        if not isinstance(self.confirmation_required, bool):
            raise TypeError("confirmation_required must be a bool")

        if not isinstance(self.compensation_inputs, Mapping):
            raise TypeError("compensation_inputs must be a mapping")

        capability = self.compensation_capability_type
        tool_name = self.compensation_tool_name

        if capability is not None:
            capability = str(capability).strip() or None

        if tool_name is not None:
            tool_name = str(tool_name).strip() or None

        object.__setattr__(self, "action_id", action_id)
        object.__setattr__(self, "mode", mode)
        object.__setattr__(
            self,
            "compensation_capability_type",
            capability,
        )
        object.__setattr__(
            self,
            "compensation_tool_name",
            tool_name,
        )
        object.__setattr__(
            self,
            "compensation_inputs",
            MappingProxyType(dict(self.compensation_inputs)),
        )
        object.__setattr__(
            self,
            "description",
            str(self.description or "").strip(),
        )
        object.__setattr__(
            self,
            "reason",
            str(self.reason or "").strip(),
        )
        object.__setattr__(
            self,
            "contract_version",
            str(self.contract_version or CONTRACT_VERSION).strip(),
        )

        self._validate_semantics()

    def _validate_semantics(self) -> None:
        if not self.reversible:
            if self.mode != "none":
                raise ValueError(
                    "Non-reversible actions must use mode='none'"
                )

            if self.compensation_capability_type is not None:
                raise ValueError(
                    "Non-reversible actions cannot define a compensation capability"
                )

            if self.compensation_tool_name is not None:
                raise ValueError(
                    "Non-reversible actions cannot define a compensation tool"
                )

            if self.compensation_inputs:
                raise ValueError(
                    "Non-reversible actions cannot define compensation inputs"
                )

            return

        if self.mode == "none":
            raise ValueError(
                "Reversible actions must define automatic or manual compensation"
            )

        if self.mode == "automatic":
            if not self.compensation_capability_type:
                raise ValueError(
                    "Automatic compensation requires compensation_capability_type"
                )

            if not self.compensation_tool_name:
                raise ValueError(
                    "Automatic compensation requires compensation_tool_name"
                )

        if self.mode == "manual" and not self.description:
            raise ValueError(
                "Manual compensation requires a human-readable description"
            )

    @property
    def has_compensation(self) -> bool:
        return self.reversible and self.mode in {"automatic", "manual"}

    @property
    def can_auto_compensate(self) -> bool:
        return (
            self.reversible
            and self.mode == "automatic"
            and bool(self.compensation_capability_type)
            and bool(self.compensation_tool_name)
        )

    @property
    def requires_human_confirmation(self) -> bool:
        return self.confirmation_required

    def as_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "reversible": self.reversible,
            "mode": self.mode,
            "compensation_capability_type": (
                self.compensation_capability_type
            ),
            "compensation_tool_name": self.compensation_tool_name,
            "compensation_inputs": dict(self.compensation_inputs),
            "description": self.description,
            "reason": self.reason,
            "confirmation_required": self.confirmation_required,
            "contract_version": self.contract_version,
        }

    @classmethod
    def non_reversible(
        cls,
        *,
        action_id: str,
        reason: str = "",
    ) -> "CompensationContract":
        return cls(
            action_id=action_id,
            reversible=False,
            mode="none",
            reason=reason,
        )

    @classmethod
    def automatic(
        cls,
        *,
        action_id: str,
        compensation_capability_type: str,
        compensation_tool_name: str,
        compensation_inputs: Optional[Mapping[str, Any]] = None,
        description: str = "",
        reason: str = "",
        confirmation_required: bool = True,
    ) -> "CompensationContract":
        return cls(
            action_id=action_id,
            reversible=True,
            mode="automatic",
            compensation_capability_type=compensation_capability_type,
            compensation_tool_name=compensation_tool_name,
            compensation_inputs=(
                {} if compensation_inputs is None else compensation_inputs
            ),
            description=description,
            reason=reason,
            confirmation_required=confirmation_required,
        )

    @classmethod
    def manual(
        cls,
        *,
        action_id: str,
        description: str,
        reason: str = "",
        confirmation_required: bool = True,
    ) -> "CompensationContract":
        return cls(
            action_id=action_id,
            reversible=True,
            mode="manual",
            description=description,
            reason=reason,
            confirmation_required=confirmation_required,
        )