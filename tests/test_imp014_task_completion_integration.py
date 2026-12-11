from __future__ import annotations

import tempfile
from pathlib import Path

from core.completion import (
    CompletionContract,
    CompletionOutcome,
    TaskCompletionIntegrator,
)


def test_verified_execution_produces_verified_task_completion() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "result.txt"
        path.write_text("verified", encoding="utf-8")

        contract = CompletionContract(
            objective="Create verified result",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        result = TaskCompletionIntegrator().evaluate(
            contract=contract,
            execution_succeeded=True,
            task_id="task-1",
            execution_id="execution-1",
        )

        assert result.decision.outcome is CompletionOutcome.VERIFIED
        assert result.decision.can_complete is True
        assert result.bundle.task_id == "task-1"
        assert result.bundle.execution_id == "execution-1"


def test_execution_success_is_not_enough() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "missing.txt"

        contract = CompletionContract(
            objective="Create verified result",
            success_criteria=(f"exists:{path}",),
            verification_methods=("filesystem",),
        )

        result = TaskCompletionIntegrator().evaluate(
            contract=contract,
            execution_succeeded=True,
        )

        assert result.decision.outcome is CompletionOutcome.FAILED
        assert result.decision.can_complete is False


def test_partial_result_cannot_complete() -> None:
    with tempfile.TemporaryDirectory() as directory:
        existing = Path(directory) / "existing.txt"
        missing = Path(directory) / "missing.txt"

        existing.write_text("ok", encoding="utf-8")

        contract = CompletionContract(
            objective="Prepare both files",
            success_criteria=(
                f"exists:{existing}",
                f"exists:{missing}",
            ),
            verification_methods=("filesystem",),
        )

        result = TaskCompletionIntegrator().evaluate(
            contract=contract,
            execution_succeeded=True,
        )

        assert result.decision.outcome is CompletionOutcome.PARTIAL
        assert result.decision.can_complete is False


def test_inconclusive_result_cannot_complete() -> None:
    contract = CompletionContract(
        objective="Determine unknown state",
        success_criteria=("unsupported:criterion",),
        verification_methods=("filesystem",),
    )

    result = TaskCompletionIntegrator().evaluate(
        contract=contract,
        execution_succeeded=True,
    )

    assert result.decision.outcome is CompletionOutcome.INCONCLUSIVE
    assert result.decision.can_complete is False


print("PASS: IMP-014 TaskCompletion integration tests: 4/4")
