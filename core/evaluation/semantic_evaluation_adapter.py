"""
Nexora semantic evaluation adapter.

This module applies a previously computed semantic completeness result to an
existing EvaluationResult without changing the evaluator's numerical scores.

The adapter has no authority to:
- approve knowledge
- promote knowledge
- stage knowledge
- write MemoryHub
- modify CandidateEvaluator
"""

from __future__ import annotations

from dataclasses import replace
from typing import Mapping


_ALLOWED_CLASSIFICATIONS = {
    "sufficient",
    "partial",
    "insufficient",
    "missing",
    "conflicting",
}


class SemanticEvaluationAdapter:
    """
    Apply semantic completeness to an existing EvaluationResult.

    The semantic classification is supplied explicitly. Computing the
    classification belongs to the semantic engine layer.
    """

    def __init__(
        self,
        *,
        evaluator_name: str = "semantic_evaluation_adapter",
    ) -> None:
        self.evaluator_name = evaluator_name

    def apply(
        self,
        evaluation,
        *,
        semantic_result: Mapping[str, object],
    ):
        classification = str(
            semantic_result.get(
                "classification",
                "",
            )
        ).strip().lower()

        if classification not in _ALLOWED_CLASSIFICATIONS:
            raise ValueError(
                "Unknown semantic classification: "
                + repr(classification)
            )

        original_decision = evaluation.decision

        # Governance invariant:
        # a hard evaluator rejection is terminal. Semantic completeness
        # may further constrain an otherwise accepted candidate, but it
        # must never revive a rejected candidate into needs_review.
        if original_decision == "rejected":
            decision = "rejected"
        elif classification == "sufficient":
            decision = original_decision
        elif classification in {
            "partial",
            "insufficient",
            "missing",
        }:
            decision = "needs_review"
        else:
            decision = "rejected"

        metadata = dict(
            evaluation.metadata or {}
        )

        metadata.update(
            {
                "semantic_completeness": classification,
                "completeness_classification": classification,
                "required_fact_coverage": (
                    semantic_result.get(
                        "signals",
                        {},
                    ).get(
                        "fact_coverage"
                    )
                    if isinstance(
                        semantic_result.get(
                            "signals"
                        ),
                        Mapping,
                    )
                    else None
                ),
                "semantic_contradiction": (
                    classification == "conflicting"
                ),
                "semantic_gate_applied": True,
                "semantic_gate_original_decision": (
                    original_decision
                ),
            }
        )

        reasoning = list(
            evaluation.reasons
        )

        semantic_reason = (
            "semantic_completeness_"
            + classification
        )

        if semantic_reason not in reasoning:
            reasoning.append(
                semantic_reason
            )

        # IMPORTANT:
        # replace() creates a new immutable-style EvaluationResult instance.
        # Existing numeric evaluator scores remain unchanged.
        return replace(
            evaluation,
            decision=decision,
            reasons=tuple(reasoning),
            evaluator=self.evaluator_name,
            metadata=metadata,
        )
