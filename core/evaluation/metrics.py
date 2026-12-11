from __future__ import annotations

"""
Small evaluation metrics used by the candidate evaluator/tests.

These are intentionally pure functions.
"""


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def evidence_coverage(valid_evidence: int, total_evidence: int) -> float:
    if total_evidence <= 0:
        return 0.0

    return clamp01(valid_evidence / total_evidence)


def evaluation_quality(
    support_score: float,
    evidence_quality_score: float,
    contradiction_score: float,
    duplicate_score: float,
) -> float:
    return clamp01(
        (clamp01(support_score) * 0.45)
        + (clamp01(evidence_quality_score) * 0.30)
        + ((1.0 - clamp01(contradiction_score)) * 0.10)
        + ((1.0 - clamp01(duplicate_score)) * 0.15)
    )
