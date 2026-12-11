from __future__ import annotations

import tempfile
from pathlib import Path

from core.completion import (
    CompletionContract,
    CompletionOutcome,
    CompletionGate,
    EvidenceBundleBuilder,
)


def _bundle(
    objective: str,
    criteria: tuple[str, ...],
):
    contract = CompletionContract(
        objective=objective,
        success_criteria=criteria,
        verification_methods=("filesystem",),
    )

    return EvidenceBundleBuilder().build(contract)


def test_only_verified_execution_can_complete() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("nexora", encoding="utf-8")

        bundle = _bundle(
            "Create result",
            (f"exists:{path}",),
        )

        decision = CompletionGate().evaluate(
            execution_succeeded=True,
            evidence_bundle=bundle,
        )

        assert decision.outcome is CompletionOutcome.VERIFIED
        assert decision.can_complete is True


def test_execution_success_without_verified_evidence_cannot_complete() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "missing.txt"

        bundle = _bundle(
            "Create result",
            (f"exists:{path}",),
        )

        decision = CompletionGate().evaluate(
            execution_succeeded=True,
            evidence_bundle=bundle,
        )

        assert decision.outcome is CompletionOutcome.FAILED
        assert decision.can_complete is False


def test_inconclusive_never_becomes_completion() -> None:
    bundle = _bundle(
        "Unknown result",
        ("unsupported:criterion",),
    )

    decision = CompletionGate().evaluate(
        execution_succeeded=True,
        evidence_bundle=bundle,
    )

    assert decision.outcome is CompletionOutcome.INCONCLUSIVE
    assert decision.can_complete is False


def test_partial_never_becomes_completion() -> None:
    with tempfile.TemporaryDirectory() as directory:
        existing = Path(directory) / "existing.txt"
        missing = Path(directory) / "missing.txt"

        existing.write_text("ok", encoding="utf-8")

        bundle = _bundle(
            "Prepare two files",
            (
                f"exists:{existing}",
                f"exists:{missing}",
            ),
        )

        decision = CompletionGate().evaluate(
            execution_succeeded=True,
            evidence_bundle=bundle,
        )

        assert decision.outcome is CompletionOutcome.PARTIAL
        assert decision.can_complete is False


def test_failed_execution_cannot_be_marked_verified() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("nexora", encoding="utf-8")

        bundle = _bundle(
            "Create result",
            (f"exists:{path}",),
        )

        decision = CompletionGate().evaluate(
            execution_succeeded=False,
            evidence_bundle=bundle,
        )

        assert decision.outcome is CompletionOutcome.FAILED
        assert decision.can_complete is False


def test_gate_rejects_non_bundle_input() -> None:
    try:
        CompletionGate().evaluate(
            execution_succeeded=True,
            evidence_bundle=None,
        )
    except TypeError:
        pass
    else:
        raise AssertionError(
            "CompletionGate must require EvidenceBundle"
        )


print("PASS: IMP-014 CompletionGate tests: 6/6")
