from __future__ import annotations

import hashlib
import os
import time
from abc import ABC, abstractmethod
from pathlib import Path

from core.completion.contracts import (
    CompletionContract,
    CompletionOutcome,
    Evidence,
    VerificationResult,
)


class CompletionVerifier(ABC):
    """Canonical deterministic verification interface."""

    @abstractmethod
    def verify(
        self,
        contract: CompletionContract,
    ) -> VerificationResult:
        """Verify a completion contract without performing the task."""

    def verify_with_evidence(
        self,
        contract: CompletionContract,
    ) -> tuple[VerificationResult, tuple[Evidence, ...]]:
        """Verify once and return the evidence produced by that verification."""
        return self.verify(contract), tuple()


class FilesystemVerifier(CompletionVerifier):
    """
    Deterministic verifier for filesystem-based completion criteria.

    Supported criterion formats:

        exists:<path>
        absent:<path>
        sha256:<path>=<hex_digest>

    The verifier observes filesystem state only.
    It never creates, deletes, or modifies the target.
    """

    def verify_with_evidence(
        self,
        contract: CompletionContract,
    ) -> tuple[VerificationResult, tuple[Evidence, ...]]:
        criteria = contract.success_criteria

        if not criteria:
            return (
                VerificationResult(
                    outcome=CompletionOutcome.INCONCLUSIVE,
                    verifier="filesystem",
                    method="filesystem",
                    reason="No filesystem success criteria were declared.",
                    verified_at=time.time(),
                ),
                tuple(),
            )

        evidence: list[Evidence] = []
        criterion_results: list[bool] = []
        supported_count = 0

        for index, criterion in enumerate(criteria, start=1):
            criterion = criterion.strip()

            if criterion.startswith("exists:"):
                supported_count += 1
                path = criterion[len("exists:"):].strip()
                exists = Path(path).exists()
                criterion_results.append(exists)
                evidence.append(
                    Evidence(
                        evidence_id=f"filesystem-{index}",
                        evidence_type="filesystem-existence",
                        source=str(path),
                        value="exists" if exists else "missing",
                        observed_at=time.time(),
                        metadata={"criterion": criterion},
                    )
                )

            elif criterion.startswith("absent:"):
                supported_count += 1
                path = criterion[len("absent:"):].strip()
                absent = not Path(path).exists()
                criterion_results.append(absent)
                evidence.append(
                    Evidence(
                        evidence_id=f"filesystem-{index}",
                        evidence_type="filesystem-absence",
                        source=str(path),
                        value="absent" if absent else "exists",
                        observed_at=time.time(),
                        metadata={"criterion": criterion},
                    )
                )

            elif criterion.startswith("sha256:"):
                supported_count += 1
                expression = criterion[len("sha256:"):].strip()

                if "=" not in expression:
                    criterion_results.append(False)
                    evidence.append(
                        Evidence(
                            evidence_id=f"filesystem-{index}",
                            evidence_type="filesystem-hash",
                            source=expression,
                            value="invalid sha256 criterion",
                            observed_at=time.time(),
                            metadata={"criterion": criterion},
                        )
                    )
                    continue

                path_text, expected_hash = expression.split("=", 1)
                path_text = path_text.strip()
                expected_hash = expected_hash.strip().lower()
                path = Path(path_text)

                if not path.is_file():
                    criterion_results.append(False)
                    evidence.append(
                        Evidence(
                            evidence_id=f"filesystem-{index}",
                            evidence_type="filesystem-hash",
                            source=path_text,
                            value="file missing",
                            observed_at=time.time(),
                            metadata={
                                "criterion": criterion,
                                "expected_sha256": expected_hash,
                            },
                        )
                    )
                    continue

                digest = hashlib.sha256()

                try:
                    with path.open("rb") as handle:
                        for chunk in iter(
                            lambda: handle.read(1024 * 1024),
                            b"",
                        ):
                            digest.update(chunk)
                except OSError as exc:
                    result = VerificationResult(
                        outcome=CompletionOutcome.INCONCLUSIVE,
                        verifier="filesystem",
                        method="filesystem",
                        criterion_results=tuple(criterion_results),
                        reason=f"Unable to read {path_text}: {exc}",
                        verified_at=time.time(),
                    )
                    return result, tuple(evidence)

                actual_hash = digest.hexdigest().lower()
                matched = actual_hash == expected_hash
                criterion_results.append(matched)

                evidence.append(
                    Evidence(
                        evidence_id=f"filesystem-{index}",
                        evidence_type="filesystem-hash",
                        source=path_text,
                        value=actual_hash,
                        observed_at=time.time(),
                        metadata={
                            "criterion": criterion,
                            "expected_sha256": expected_hash,
                            "matched": matched,
                        },
                    )
                )

            else:
                criterion_results.append(False)

        if supported_count == 0:
            outcome = CompletionOutcome.INCONCLUSIVE
            reason = (
                "No supported filesystem verification criteria were declared."
            )
        elif all(criterion_results):
            outcome = CompletionOutcome.VERIFIED
            reason = (
                "All supported filesystem completion criteria were satisfied."
            )
        elif any(criterion_results):
            outcome = CompletionOutcome.PARTIAL
            reason = "Some filesystem completion criteria were satisfied."
        else:
            outcome = CompletionOutcome.FAILED
            reason = "Filesystem completion criteria were not satisfied."

        result = VerificationResult(
            outcome=outcome,
            verifier="filesystem",
            method="filesystem",
            criterion_results=tuple(criterion_results),
            evidence_ids=tuple(item.evidence_id for item in evidence),
            reason=reason,
            verified_at=time.time(),
        )

        return result, tuple(evidence)

    def verify(
        self,
        contract: CompletionContract,
    ) -> VerificationResult:
        result, _ = self.verify_with_evidence(contract)
        return result



def collect_evidence(
    verifier: CompletionVerifier,
    contract: CompletionContract,
) -> tuple[VerificationResult, tuple[Evidence, ...]]:
    """
    Execute deterministic verification and materialize its evidence.

    This helper is deliberately limited to the current filesystem verifier
    until a generic evidence-producing interface is established.
    """

    result = verifier.verify(contract)

    evidence: list[Evidence] = []

    if isinstance(verifier, FilesystemVerifier):
        for index, criterion in enumerate(contract.success_criteria, start=1):
            criterion = criterion.strip()

            if criterion.startswith("exists:"):
                path = criterion[len("exists:"):].strip()
                exists = Path(path).exists()
                evidence.append(
                    Evidence(
                        evidence_id=f"filesystem-{index}",
                        evidence_type="filesystem-existence",
                        source=str(path),
                        value="exists" if exists else "missing",
                        observed_at=time.time(),
                        metadata={"criterion": criterion},
                    )
                )

            elif criterion.startswith("absent:"):
                path = criterion[len("absent:"):].strip()
                absent = not Path(path).exists()
                evidence.append(
                    Evidence(
                        evidence_id=f"filesystem-{index}",
                        evidence_type="filesystem-absence",
                        source=str(path),
                        value="absent" if absent else "exists",
                        observed_at=time.time(),
                        metadata={"criterion": criterion},
                    )
                )

    return result, tuple(evidence)
