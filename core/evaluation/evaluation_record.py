"""
Canonical evaluation result for knowledge candidates.

Evaluation confidence is deliberately separate from extraction
confidence.

Extraction confidence:
    How confident the extractor is that it correctly represented
    the source.

Evaluation confidence:
    How confident the evaluator is that the candidate is sufficiently
    supported and reusable.

Both use 0.0 .. 1.0.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping


_ALLOWED_DECISIONS = {
    "accepted",
    "rejected",
    "needs_review",
}


@dataclass(frozen=True)
class EvaluationResult:
    """
    Result of evaluating a KnowledgeCandidate.

    This record does not itself promote or persist knowledge.
    """

    candidate_id: str
    decision: str
    evaluation_confidence: float
    support_score: float
    evidence_quality_score: float
    contradiction_score: float
    duplicate_score: float
    reasons: tuple[str, ...] = ()
    evaluator: str = ""
    evaluated_at: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.candidate_id).strip():
            raise ValueError(
                "candidate_id must not be empty."
            )

        if self.decision not in _ALLOWED_DECISIONS:
            raise ValueError(
                f"Unsupported evaluation decision: {self.decision}"
            )

        for name in (
            "evaluation_confidence",
            "support_score",
            "evidence_quality_score",
            "contradiction_score",
            "duplicate_score",
        ):
            value = float(getattr(self, name))
            if not 0.0 <= value <= 1.0:
                raise ValueError(
                    f"{name} must be between 0.0 and 1.0."
                )

    @property
    def accepted(self) -> bool:
        return self.decision == "accepted"

    @property
    def requires_review(self) -> bool:
        return self.decision == "needs_review"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Explicit alias matching the architecture terminology.
EvaluationRecord = EvaluationResult
