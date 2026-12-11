from __future__ import annotations

from core.completion import (
    CompletionContract,
    CompletionGate,
    EvidenceBundleBuilder,
)


class VerifiedTaskResult:
    """
    Internal immutable representation of a verified TaskEngine result.

    Kept private to the integration boundary for now.
    """

    def __init__(self, output: str, bundle, decision) -> None:
        self.output = output
        self.bundle = bundle
        self.decision = decision


class TaskCompletionIntegrator:
    """
    Bridges TaskEngine execution into the canonical completion model.

    It does not execute work, own checkpoints, publish lifecycle events,
    or mutate runtime state.
    """

    def __init__(
        self,
        evidence_builder: EvidenceBundleBuilder | None = None,
        completion_gate: CompletionGate | None = None,
    ) -> None:
        self.evidence_builder = (
            evidence_builder
            if evidence_builder is not None
            else EvidenceBundleBuilder()
        )
        self.completion_gate = (
            completion_gate
            if completion_gate is not None
            else CompletionGate()
        )

    def evaluate(
        self,
        *,
        contract: CompletionContract,
        execution_succeeded: bool,
        task_id=None,
        execution_id=None,
    ):
        bundle = self.evidence_builder.build(
            contract,
            task_id=task_id,
            execution_id=execution_id,
        )

        decision = self.completion_gate.evaluate(
            execution_succeeded=execution_succeeded,
            evidence_bundle=bundle,
        )

        return VerifiedTaskResult(
            output="",
            bundle=bundle,
            decision=decision,
        )


__all__ = [
    "TaskCompletionIntegrator",
    "VerifiedTaskResult",
]
