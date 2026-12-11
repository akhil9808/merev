from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from core.completion.contracts import (
    CompletionContract,
    CompletionOutcome,
    Evidence,
    VerificationResult,
)
from core.completion.verification import (
    CompletionVerifier,
    FilesystemVerifier,
)


VERIFIED = "VERIFIED"
MISMATCH = "MISMATCH"
UNABLE_TO_VERIFY = "UNABLE_TO_VERIFY"

VALID_OUTCOMES = frozenset({
    VERIFIED,
    MISMATCH,
    UNABLE_TO_VERIFY,
})


@dataclass(frozen=True)
class PostCompensationVerification:
    """
    Immutable B7 post-compensation verification result.
    """

    outcome: str
    verifier: str
    method: str
    criterion_results: tuple[bool, ...]
    evidence_ids: tuple[str, ...]
    evidence: tuple[Evidence, ...]
    reason: str
    verified_at: float
    verification_result: VerificationResult

    def __post_init__(self) -> None:
        if self.outcome not in VALID_OUTCOMES:
            raise ValueError(
                f"Invalid post-compensation verification outcome: "
                f"{self.outcome!r}"
            )

        if not self.verifier.strip():
            raise ValueError(
                "PostCompensationVerification.verifier must not be empty"
            )

        if not self.method.strip():
            raise ValueError(
                "PostCompensationVerification.method must not be empty"
            )

        if not isinstance(self.criterion_results, tuple):
            raise TypeError(
                "criterion_results must be a tuple"
            )

        if not isinstance(self.evidence_ids, tuple):
            raise TypeError(
                "evidence_ids must be a tuple"
            )

        if not isinstance(self.evidence, tuple):
            raise TypeError(
                "evidence must be a tuple"
            )

        if not isinstance(
            self.verification_result,
            VerificationResult,
        ):
            raise TypeError(
                "verification_result must be VerificationResult"
            )

        if self.verified_at <= 0:
            raise ValueError(
                "verified_at must be positive"
            )

    @property
    def verified(self) -> bool:
        return self.outcome == VERIFIED

    def as_dict(self) -> dict:
        return {
            "outcome": self.outcome,
            "verifier": self.verifier,
            "method": self.method,
            "criterion_results": list(
                self.criterion_results
            ),
            "evidence_ids": list(
                self.evidence_ids
            ),
            "evidence": [
                {
                    "evidence_id": item.evidence_id,
                    "evidence_type": item.evidence_type,
                    "source": item.source,
                    "value": item.value,
                    "observed_at": item.observed_at,
                    "metadata": dict(item.metadata),
                }
                for item in self.evidence
            ],
            "reason": self.reason,
            "verified_at": self.verified_at,
            "verification_result": {
                "outcome": (
                    self.verification_result.outcome.value
                    if hasattr(
                        self.verification_result.outcome,
                        "value",
                    )
                    else str(
                        self.verification_result.outcome
                    )
                ),
                "verifier": self.verification_result.verifier,
                "method": self.verification_result.method,
                "criterion_results": list(
                    self.verification_result.criterion_results
                ),
                "evidence_ids": list(
                    self.verification_result.evidence_ids
                ),
                "reason": self.verification_result.reason,
                "verified_at": self.verification_result.verified_at,
            },
        }


class PostCompensationVerifier:
    """
    B7 read-only verification boundary.

    Delegates state observation to an existing canonical
    CompletionVerifier. It never mutates the target state.
    """

    def __init__(
        self,
        verifier: Optional[CompletionVerifier] = None,
    ) -> None:
        self._verifier = (
            verifier
            if verifier is not None
            else FilesystemVerifier()
        )

        if not isinstance(
            self._verifier,
            CompletionVerifier,
        ):
            raise TypeError(
                "verifier must implement CompletionVerifier"
            )

    @property
    def verifier(self) -> CompletionVerifier:
        return self._verifier

    @staticmethod
    def _map_outcome(
        outcome: CompletionOutcome,
    ) -> str:
        if outcome is CompletionOutcome.VERIFIED:
            return VERIFIED

        if outcome in {
            CompletionOutcome.PARTIAL,
            CompletionOutcome.FAILED,
        }:
            return MISMATCH

        return UNABLE_TO_VERIFY

    def verify(
        self,
        contract: CompletionContract,
    ) -> PostCompensationVerification:
        if not isinstance(
            contract,
            CompletionContract,
        ):
            raise TypeError(
                "contract must be CompletionContract"
            )

        result, evidence = (
            self._verifier.verify_with_evidence(
                contract
            )
        )

        outcome = self._map_outcome(
            result.outcome
        )

        return PostCompensationVerification(
            outcome=outcome,
            verifier=result.verifier,
            method=result.method,
            criterion_results=tuple(
                result.criterion_results
            ),
            evidence_ids=tuple(
                result.evidence_ids
            ),
            evidence=tuple(evidence),
            reason=result.reason,
            verified_at=result.verified_at,
            verification_result=result,
        )


__all__ = [
    "VERIFIED",
    "MISMATCH",
    "UNABLE_TO_VERIFY",
    "PostCompensationVerification",
    "PostCompensationVerifier",
]
