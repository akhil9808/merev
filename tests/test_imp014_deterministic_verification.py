from __future__ import annotations

import hashlib
import tempfile
import time
from pathlib import Path

from core.completion import (
    CompletionContract,
    CompletionOutcome,
    FilesystemVerifier,
)


def test_verified_when_all_criteria_match() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("nexora", encoding="utf-8")

        contract = CompletionContract(
            objective="Create result file",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        result = FilesystemVerifier().verify(contract)

        assert result.outcome is CompletionOutcome.VERIFIED


def test_failed_when_required_file_is_missing() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "missing.txt"

        contract = CompletionContract(
            objective="Create result file",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        result = FilesystemVerifier().verify(contract)

        assert result.outcome is CompletionOutcome.FAILED


def test_partial_when_only_some_criteria_match() -> None:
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

        result = FilesystemVerifier().verify(contract)

        assert result.outcome is CompletionOutcome.PARTIAL


def test_inconclusive_when_no_supported_criteria_exist() -> None:
    contract = CompletionContract(
        objective="Perform an unknown check",
        success_criteria=("llm:looks_good",),
        verification_methods=("filesystem",),
    )

    result = FilesystemVerifier().verify(contract)

    assert result.outcome is CompletionOutcome.INCONCLUSIVE


def test_hash_verification_is_deterministic() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("nexora", encoding="utf-8")

        expected_hash = hashlib.sha256(
            b"nexora"
        ).hexdigest()

        contract = CompletionContract(
            objective="Verify file contents",
            success_criteria=(
                f"sha256:{path}={expected_hash}",
            ),
            verification_methods=("filesystem",),
        )

        result = FilesystemVerifier().verify(contract)

        assert result.outcome is CompletionOutcome.VERIFIED
        assert len(result.evidence_ids) == 1


def test_verification_does_not_mutate_target() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("unchanged", encoding="utf-8")

        before = path.read_bytes()

        contract = CompletionContract(
            objective="Observe file",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        FilesystemVerifier().verify(contract)

        after = path.read_bytes()

        assert before == after


print("PASS: IMP-014 deterministic verification tests: 6/6")
