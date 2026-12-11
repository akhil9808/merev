"""
Canonical contract for self-improvement execution.

An ImprovementSpec describes what an improvement means without
claiming that the improvement can actually be executed.

Execution capability remains a separate concern.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class ImprovementSpec:
    """
    Canonical representation of one self-improvement proposal.

    execution_mode values:
        "unsupported"      - no execution capability exists yet
        "governed_tool"    - may be routed to governed tool creation
        "implemented"      - a real execution handler exists
    """

    improvement: str
    target_system: str
    capability: str
    execution_mode: str = "unsupported"
    source: str = "evolution_engine"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.improvement, str) or not self.improvement.strip():
            raise ValueError("ImprovementSpec.improvement must be a non-empty string.")

        if not isinstance(self.target_system, str) or not self.target_system.strip():
            raise ValueError("ImprovementSpec.target_system must be a non-empty string.")

        if not isinstance(self.capability, str) or not self.capability.strip():
            raise ValueError("ImprovementSpec.capability must be a non-empty string.")

        allowed_modes = {
            "unsupported",
            "governed_tool",
            "implemented",
        }

        if self.execution_mode not in allowed_modes:
            raise ValueError(
                f"Unsupported ImprovementSpec.execution_mode: "
                f"{self.execution_mode!r}"
            )

        if not isinstance(self.metadata, dict):
            raise ValueError(
                "ImprovementSpec.metadata must be a dictionary."
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImprovementSpec":
        if not isinstance(data, dict):
            raise TypeError("ImprovementSpec requires a dictionary.")

        return cls(
            improvement=str(data["improvement"]),
            target_system=str(data["target_system"]),
            capability=str(data["capability"]),
            execution_mode=str(
                data.get("execution_mode", "unsupported")
            ),
            source=str(
                data.get("source", "evolution_engine")
            ),
            metadata=dict(
                data.get("metadata", {})
            ),
        )

    @classmethod
    def governed_tool_creation(
        cls,
        improvement: str,
        tool_name: str,
        description: str,
    ) -> "ImprovementSpec":
        return cls(
            improvement=improvement,
            target_system="tool_system",
            capability="tool_creation",
            execution_mode="governed_tool",
            source="evolution_engine",
            metadata={
                "tool_name": tool_name,
                "description": description,
            },
        )


    @classmethod
    def unsupported(
        cls,
        improvement: str,
        target_system: str,
    ) -> "ImprovementSpec":
        return cls(
            improvement=improvement,
            target_system=target_system,
            capability="none",
            execution_mode="unsupported",
        )
