"""
Repository Health Score
"""

from __future__ import annotations


def calculate_health(
    violations,
    cleanup,
) -> int:

    score = 100

    score -= len(violations) * 10

    score -= len(cleanup["ARCHIVE"]) * 2

    score -= len(cleanup["DELETE"]) * 5

    score -= len(cleanup["REVIEW"]) * 5

    return max(score, 0)