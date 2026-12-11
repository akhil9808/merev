from __future__ import annotations

"""
Compatibility helpers for evaluation quality.

The canonical representation remains EvaluationResult with normalized
0..1 scores. No 0..100 conversion is performed here unless explicitly
requested by a caller.
"""


def quality_score(evaluation_result) -> float:
    """
    Return the normalized overall evaluation confidence.
    """

    value = getattr(
        evaluation_result,
        "evaluation_confidence",
        0.0,
    )

    return max(0.0, min(1.0, float(value)))


def quality_percent(evaluation_result) -> float:
    """
    Presentation-only conversion to percentage.
    """

    return quality_score(evaluation_result) * 100.0
