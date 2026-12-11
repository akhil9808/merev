from __future__ import annotations

"""
Candidate-level evaluation boundary.

This module evaluates extracted KnowledgeCandidate objects.

Important architectural boundary:

    extraction confidence
        !=
    evaluation confidence
        !=
    approval

The evaluator does not persist, approve, promote, modify code, or invoke
the evolution subsystem.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from core.learning.knowledge_contract import KnowledgeCandidate
from core.evaluation.evaluation_record import EvaluationResult


@dataclass(frozen=True)
class EvaluationPolicy:
    """
    Conservative deterministic policy.

    Scores are normalized to 0..1.
    """

    minimum_evidence_quality: float = 0.60
    minimum_support: float = 0.60
    acceptance_threshold: float = 0.70
    review_threshold: float = 0.45


class CandidateEvaluator:
    """
    Evaluate a KnowledgeCandidate using its own evidence and optional
    existing knowledge records.

    This intentionally starts deterministic.

    LLM-based judging can be introduced later as an evaluator implementation,
    but it must produce the same EvaluationResult contract rather than bypass
    the evaluation boundary.
    """

    evaluator_name = "deterministic_candidate_evaluator"

    def __init__(
        self,
        policy: EvaluationPolicy | None = None,
    ):
        self.policy = policy or EvaluationPolicy()

    @staticmethod
    def _text(value: object) -> str:
        return str(value or "").strip()

    @staticmethod
    def _tokens(text: str) -> set[str]:
        cleaned = (
            text.lower()
            .replace(",", " ")
            .replace(".", " ")
            .replace(":", " ")
            .replace(";", " ")
            .replace("(", " ")
            .replace(")", " ")
            .replace("[", " ")
            .replace("]", " ")
            .replace("-", " ")
        )

        return {
            token
            for token in cleaned.split()
            if len(token) >= 3
        }

    @classmethod
    def _similarity(cls, left: str, right: str) -> float:
        a = cls._tokens(left)
        b = cls._tokens(right)

        if not a or not b:
            return 0.0

        intersection = len(a & b)
        union = len(a | b)

        if union == 0:
            return 0.0

        return intersection / union

    @classmethod
    def _duplicate_score(
        cls,
        candidate: KnowledgeCandidate,
        existing_knowledge: Iterable[dict] | None,
    ) -> float:
        if not existing_knowledge:
            return 0.0

        best = 0.0

        candidate_text = (
            f"{candidate.subject} {candidate.claim}"
        )

        for existing in existing_knowledge:
            existing_text = (
                f"{existing.get('subject', '')} "
                f"{existing.get('lesson', existing.get('claim', ''))}"
            )

            best = max(
                best,
                cls._similarity(candidate_text, existing_text),
            )

        return min(1.0, best)

    @staticmethod
    def _contradiction_score(candidate: KnowledgeCandidate) -> float:
        """
        Conservative first implementation.

        We do NOT infer contradiction merely from unrelated language.

        Explicit contradiction detection will be a later evaluator capability.
        For now the candidate receives no contradiction penalty unless metadata
        explicitly identifies a contradiction.
        """

        metadata = candidate.metadata or {}

        if metadata.get("contradiction_detected") is True:
            return 1.0

        return 0.0

    @staticmethod
    def _evidence_quality(candidate: KnowledgeCandidate) -> float:
        evidence = candidate.evidence

        if not evidence:
            return 0.0

        valid = 0

        for item in evidence:
            if (
                item.evidence_id
                and item.source_type
                and item.source_locator
                and item.supporting_content
                and item.content_fingerprint
            ):
                valid += 1

        return valid / len(evidence)

    @staticmethod
    def _support_score(candidate: KnowledgeCandidate) -> float:
        """
        Initial support score.

        The current contract requires grounded evidence, so a candidate with
        valid evidence receives baseline support. Stronger semantic support
        scoring belongs in a later evaluator implementation.
        """

        evidence = candidate.evidence

        if not evidence:
            return 0.0

        quality = CandidateEvaluator._evidence_quality(candidate)

        if quality <= 0:
            return 0.0

        # Extraction confidence informs, but does not equal, evaluation
        # confidence.
        return min(
            1.0,
            (quality * 0.75)
            + (candidate.extraction_confidence * 0.25),
        )

    def evaluate(
        self,
        candidate: KnowledgeCandidate,
        *,
        existing_knowledge: Iterable[dict] | None = None,
    ) -> EvaluationResult:

        evidence_quality = self._evidence_quality(candidate)
        support = self._support_score(candidate)
        duplicate = self._duplicate_score(
            candidate,
            existing_knowledge,
        )
        contradiction = self._contradiction_score(candidate)

        reasons: list[str] = []

        if not candidate.evidence:
            reasons.append("candidate_has_no_evidence")

        if evidence_quality < self.policy.minimum_evidence_quality:
            reasons.append("evidence_quality_below_threshold")

        if support < self.policy.minimum_support:
            reasons.append("support_below_threshold")

        if duplicate >= 0.85:
            reasons.append("strong_duplicate_signal")
        elif duplicate >= 0.65:
            reasons.append("possible_duplicate")

        if contradiction > 0:
            reasons.append("contradiction_signal")

        # Aggregate evaluation confidence.

        evaluation_confidence = (
            (support * 0.45)
            + (evidence_quality * 0.30)
            + ((1.0 - duplicate) * 0.15)
            + ((1.0 - contradiction) * 0.10)
        )

        if not candidate.evidence:
            decision = "rejected"

        elif contradiction >= 0.85:
            decision = "rejected"

        elif duplicate >= 0.85:
            decision = "needs_review"

        elif (
            support >= self.policy.acceptance_threshold
            and evidence_quality >= self.policy.minimum_evidence_quality
            and contradiction < 0.50
            and duplicate < 0.65
        ):
            decision = "accepted"

        elif evaluation_confidence >= self.policy.review_threshold:
            decision = "needs_review"

        else:
            decision = "rejected"

        if not reasons:
            reasons.append("candidate_meets_current_evaluation_policy")

        return EvaluationResult(
            candidate_id=candidate.candidate_id,
            decision=decision,
            evaluation_confidence=max(
                0.0,
                min(1.0, evaluation_confidence),
            ),
            support_score=max(
                0.0,
                min(1.0, support),
            ),
            evidence_quality_score=max(
                0.0,
                min(1.0, evidence_quality),
            ),
            contradiction_score=max(
                0.0,
                min(1.0, contradiction),
            ),
            duplicate_score=max(
                0.0,
                min(1.0, duplicate),
            ),
            reasons=tuple(reasons),
            evaluator=self.evaluator_name,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            metadata={
                "policy_acceptance_threshold":
                    self.policy.acceptance_threshold,
                "policy_review_threshold":
                    self.policy.review_threshold,
            },
        )
