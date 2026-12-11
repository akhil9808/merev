from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from core.completion.contracts import (
    CompletionContract,
    CompletionOutcome,
    Evidence,
    EvidenceBundle,
    VerificationResult,
)
from core.completion.verification import (
    CompletionVerifier,
    FilesystemVerifier,
)


@dataclass(frozen=True)
class VerificationReport:
    result: VerificationResult
    evidence: tuple[Evidence, ...]


class EvidenceBundleBuilder:
    """
    Canonical builder for immutable EvidenceBundle instances.

    The builder assembles observed evidence and verification results.
    It does not execute the task and does not change task/runtime state.
    """

    def __init__(
        self,
        verifier: CompletionVerifier | None = None,
    ) -> None:
        self.verifier = verifier or FilesystemVerifier()

    def verify(
        self,
        contract: CompletionContract,
    ) -> VerificationReport:
        if not isinstance(contract, CompletionContract):
            raise TypeError(
                "contract must be CompletionContract"
            )

        result, evidence = self.verifier.verify_with_evidence(contract)

        return VerificationReport(
            result=result,
            evidence=evidence,
        )

    def build(
        self,
        contract: CompletionContract,
        *,
        execution_id: str | None = None,
        task_id: str | None = None,
        objective: str | None = None,
    ) -> EvidenceBundle:
        report = self.verify(contract)

        resolved_objective = (
            objective
            if objective is not None
            else contract.objective
        )

        evidence_ids = {
            item.evidence_id
            for item in report.evidence
        }

        result_ids = set(report.result.evidence_ids)

        if report.result.evidence_ids and not result_ids.issubset(
            evidence_ids
        ):
            raise ValueError(
                "VerificationResult references evidence that is "
                "not present in the EvidenceBundle."
            )

        return EvidenceBundle(
            objective=resolved_objective,
            contract=contract,
            verification_results=(report.result,),
            evidence=report.evidence,
            execution_id=execution_id,
            task_id=task_id,
            final_outcome=report.result.outcome,
        )


def build_evidence_bundle(
    contract: CompletionContract,
    *,
    execution_id: str | None = None,
    task_id: str | None = None,
    objective: str | None = None,
    verifier: CompletionVerifier | None = None,
) -> EvidenceBundle:
    """Build one canonical immutable EvidenceBundle."""
    return EvidenceBundleBuilder(verifier=verifier).build(
        contract,
        execution_id=execution_id,
        task_id=task_id,
        objective=objective,
    )


__all__ = [
    "EvidenceBundleBuilder",
    "VerificationReport",
    "build_evidence_bundle",
]
