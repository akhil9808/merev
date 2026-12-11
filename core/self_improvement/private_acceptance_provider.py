from __future__ import annotations

from typing import Any, Protocol


class PrivateAcceptanceProvider(Protocol):
    """
    Trusted external/private acceptance boundary.

    The provider owns the hidden acceptance dataset and decision.
    Candidate-controlled metadata must never be used as authority.
    """

    def evaluate(
        self,
        request: Any,
    ) -> dict:
        ...


class UnavailablePrivateAcceptanceProvider:
    """
    Fail-closed provider used when no trusted implementation
    is configured.
    """

    def evaluate(
        self,
        request: Any,
    ) -> dict:

        return {
            "allowed":
                False,
            "reason":
                "trusted private acceptance provider unavailable",
        }


__all__ = [
    "PrivateAcceptanceProvider",
    "UnavailablePrivateAcceptanceProvider",
]
