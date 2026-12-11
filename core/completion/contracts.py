from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping, Tuple


class CompletionOutcome(str, Enum):
    VERIFIED = "VERIFIED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    INCONCLUSIVE = "INCONCLUSIVE"


@dataclass(frozen=True)
class CompletionContract:
    objective: str
    preconditions: Tuple[str, ...] = field(default_factory=tuple)
    constraints: Tuple[str, ...] = field(default_factory=tuple)
    success_criteria: Tuple[str, ...] = field(default_factory=tuple)
    verification_methods: Tuple[str, ...] = field(default_factory=tuple)
    evidence_requirements: Tuple[str, ...] = field(default_factory=tuple)
    failure_criteria: Tuple[str, ...] = field(default_factory=tuple)
    timeout_seconds: float | None = None
    rollback_required: bool = False
    escalation_required: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.objective, str) or not self.objective.strip():
            raise ValueError("CompletionContract.objective must not be empty")

        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError(
                "CompletionContract.timeout_seconds must be positive"
            )


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    evidence_type: str
    source: str
    value: str
    observed_at: float
    metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for field_name in (
            "evidence_id",
            "evidence_type",
            "source",
            "value",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"Evidence.{field_name} must not be empty"
                )

        if self.observed_at <= 0:
            raise ValueError("Evidence.observed_at must be positive")


@dataclass(frozen=True)
class VerificationResult:
    outcome: CompletionOutcome
    verifier: str
    method: str
    criterion_results: Tuple[bool, ...] = field(default_factory=tuple)
    evidence_ids: Tuple[str, ...] = field(default_factory=tuple)
    reason: str = ""
    verified_at: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, CompletionOutcome):
            raise TypeError(
                "VerificationResult.outcome must be CompletionOutcome"
            )

        if not self.verifier.strip():
            raise ValueError(
                "VerificationResult.verifier must not be empty"
            )

        if not self.method.strip():
            raise ValueError(
                "VerificationResult.method must not be empty"
            )


@dataclass(frozen=True)
class EvidenceBundle:
    objective: str
    contract: CompletionContract
    verification_results: Tuple[VerificationResult, ...] = field(
        default_factory=tuple
    )
    evidence: Tuple[Evidence, ...] = field(default_factory=tuple)
    execution_id: str | None = None
    task_id: str | None = None
    final_outcome: CompletionOutcome = CompletionOutcome.INCONCLUSIVE

    def __post_init__(self) -> None:
        if not self.objective.strip():
            raise ValueError(
                "EvidenceBundle.objective must not be empty"
            )

        if not isinstance(self.contract, CompletionContract):
            raise TypeError(
                "EvidenceBundle.contract must be CompletionContract"
            )

        if not isinstance(self.final_outcome, CompletionOutcome):
            raise TypeError(
                "EvidenceBundle.final_outcome must be CompletionOutcome"
            )
