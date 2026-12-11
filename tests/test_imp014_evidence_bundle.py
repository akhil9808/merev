from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

from core.completion import (
    CompletionContract,
    CompletionOutcome,
    EvidenceBundleBuilder,
    build_evidence_bundle,
)


def test_verified_bundle_contains_matching_result_and_evidence() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("nexora", encoding="utf-8")

        contract = CompletionContract(
            objective="Create result file",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
            evidence_requirements=("filesystem observation",),
        )

        bundle = build_evidence_bundle(
            contract,
            task_id="task-1",
            execution_id="execution-1",
        )

        assert bundle.final_outcome.value == "VERIFIED"
        assert len(bundle.verification_results) == 1
        assert len(bundle.evidence) == 1
        assert (
            bundle.verification_results[0].evidence_ids
            == ("filesystem-1",)
        )


def test_failed_bundle_preserves_failed_outcome() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "missing.txt"

        contract = CompletionContract(
            objective="Create result file",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        bundle = build_evidence_bundle(contract)

        assert bundle.final_outcome.value == "FAILED"
        assert bundle.verification_results[0].outcome.value == "FAILED"


def test_partial_bundle_preserves_partial_outcome() -> None:
    with tempfile.TemporaryDirectory() as directory:
        existing = Path(directory) / "existing.txt"
        missing = Path(directory) / "missing.txt"

        existing.write_text("ok", encoding="utf-8")

        contract = CompletionContract(
            objective="Prepare files",
            success_criteria=(
                f"exists:{existing}",
                f"exists:{missing}",
            ),
            verification_methods=("filesystem",),
        )

        bundle = EvidenceBundleBuilder().build(contract)

        assert bundle.final_outcome.value == "PARTIAL"
        assert len(bundle.evidence) == 2


def test_inconclusive_bundle_is_not_promoted_to_success() -> None:
    contract = CompletionContract(
        objective="Unknown completion check",
        success_criteria=("unsupported:criterion",),
        verification_methods=("filesystem",),
    )

    bundle = build_evidence_bundle(contract)

    assert bundle.final_outcome.value == "INCONCLUSIVE"


def test_bundle_preserves_execution_provenance() -> None:
    contract = CompletionContract(
        objective="Observe target",
        success_criteria=(),
    )

    bundle = build_evidence_bundle(
        contract,
        task_id="task-42",
        execution_id="execution-42",
    )

    assert bundle.task_id == "task-42"
    assert bundle.execution_id == "execution-42"


def test_hash_evidence_is_carried_into_bundle() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("nexora", encoding="utf-8")

        digest = hashlib.sha256(
            b"nexora"
        ).hexdigest()

        contract = CompletionContract(
            objective="Verify file",
            success_criteria=(
                f"sha256:{path}={digest}",
            ),
            verification_methods=("filesystem",),
            evidence_requirements=("sha256",),
        )

        bundle = build_evidence_bundle(contract)

        assert bundle.final_outcome.value == "VERIFIED"
        assert len(bundle.evidence) == 1
        assert bundle.evidence[0].metadata["matched"] is True


print("PASS: IMP-014 EvidenceBundle tests: 6/6")
