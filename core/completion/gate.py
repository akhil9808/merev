from __future__ import annotations

from dataclasses import dataclass

from core.completion.contracts import (
    CompletionOutcome,
    EvidenceBundle,
)


@dataclass(frozen=True)
class CompletionDecision:
    """
    Canonical decision about whether a task may be treated as
    verified complete.

    `can_complete` is deliberately stricter than execution success.
    """

    outcome: CompletionOutcome
    can_complete: bool
    reason: str


class CompletionGate:
    """
    Boundary between execution outcome and authoritative completion.

    Rules:

    VERIFIED:
        execution succeeded AND independent verification is VERIFIED.

    PARTIAL:
        verification established only part of the requested objective.

    FAILED:
        verification failed, or execution failed without evidence of
        a partially satisfied objective.

    INCONCLUSIVE:
        verification cannot establish the requested outcome.

    No state other than VERIFIED permits authoritative completion.
    """

    def evaluate(
        self,
        *,
        execution_succeeded: bool,
        evidence_bundle: EvidenceBundle,
    ) -> CompletionDecision:

        if not isinstance(evidence_bundle, EvidenceBundle):
            raise TypeError(
                "evidence_bundle must be EvidenceBundle"
            )

        verified_outcome = evidence_bundle.final_outcome

        if verified_outcome is CompletionOutcome.VERIFIED:
            if execution_succeeded:
                return CompletionDecision(
                    outcome=CompletionOutcome.VERIFIED,
                    can_complete=True,
                    reason=(
                        "Execution succeeded and independent "
                        "verification established completion."
                    ),
                )

            return CompletionDecision(
                outcome=CompletionOutcome.FAILED,
                can_complete=False,
                reason=(
                    "Verification indicates completion, but the "
                    "execution path reported failure."
                ),
            )

        if verified_outcome is CompletionOutcome.PARTIAL:
            return CompletionDecision(
                outcome=CompletionOutcome.PARTIAL,
                can_complete=False,
                reason=(
                    "Only part of the completion contract was verified."
                ),
            )

        if verified_outcome is CompletionOutcome.FAILED:
            return CompletionDecision(
                outcome=CompletionOutcome.FAILED,
                can_complete=False,
                reason=(
                    "Completion criteria were not satisfied."
                ),
            )

        return CompletionDecision(
            outcome=CompletionOutcome.INCONCLUSIVE,
            can_complete=False,
            reason=(
                "Available evidence is insufficient to establish "
                "completion."
            ),
        )


def evaluate_completion(
    *,
    execution_succeeded: bool,
    evidence_bundle: EvidenceBundle,
) -> CompletionDecision:
    """Evaluate one EvidenceBundle against execution status."""
    return CompletionGate().evaluate(
        execution_succeeded=execution_succeeded,
        evidence_bundle=evidence_bundle,
    )


__all__ = [
    "CompletionDecision",
    "CompletionGate",
    "evaluate_completion",
]
