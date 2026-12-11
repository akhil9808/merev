from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.self_improvement.private_acceptance_provider import (
    PrivateAcceptanceProvider,
    UnavailablePrivateAcceptanceProvider,
)


@dataclass(frozen=True)
class PrivateAcceptanceDecision:
    allowed: bool
    reason: str


class PrivateAcceptanceEvaluator:
    """
    Trusted boundary for private acceptance evidence.

    Candidate-provided private_acceptance metadata is never
    authoritative.
    """

    def __init__(
        self,
        provider: PrivateAcceptanceProvider | None = None,
    ) -> None:

        self._provider = (
            provider
            if provider is not None
            else UnavailablePrivateAcceptanceProvider()
        )

        if not hasattr(
            self._provider,
            "evaluate",
        ):
            raise TypeError(
                "private acceptance provider must expose "
                "evaluate()."
            )

    def evaluate(
        self,
        request: Any,
    ) -> dict:

        result = self._provider.evaluate(
            request
        )

        if not isinstance(
            result,
            dict,
        ):
            raise TypeError(
                "private acceptance provider "
                "must return a dict."
            )

        allowed = (
            result.get(
                "allowed",
                False,
            )
        )

        if not isinstance(
            allowed,
            bool,
        ):
            raise TypeError(
                "private acceptance decision "
                "'allowed' must be bool."
            )

        reason = str(
            result.get(
                "reason",
                "",
            )
        ).strip()

        return {
            "allowed":
                allowed,
            "reason":
                reason
                or (
                    "private acceptance provider "
                    "returned no reason"
                ),
        }


__all__ = [
    "PrivateAcceptanceDecision",
    "PrivateAcceptanceEvaluator",
]
