from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class GapClassification:
    """
    Knowledge-state classification produced from already-retrieved evidence.

    This object does not perform retrieval, embedding, evaluation, approval,
    persistence, or promotion. It only orchestrates signals already available
    in the cognition result.
    """

    query: str
    classification: str
    confidence: float
    signals: dict[str, Any] = field(default_factory=dict)
    evidence: tuple[dict[str, Any], ...] = ()
    reasoning: tuple[str, ...] = ()
    provenance: tuple[dict[str, Any], ...] = ()


class KnowledgeGapAnalyzer:

    # ------------------------------------------------------------------
    # KNOWLEDGE-STATE LABELS
    # ------------------------------------------------------------------

    SUFFICIENT = "sufficient"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"
    MISSING = "missing"
    CONFLICTING = "conflicting"

    def __init__(self):
        print(
            "[KnowledgeGapAnalyzer] Ready"
        )

    # ------------------------------------------------------------------
    # EXISTING ANALYZE CONTRACT
    # ------------------------------------------------------------------

    def analyze(
        self,
        cognition_result: dict,
    ) -> list:
        """
        Preserve the original structural-gap contract.

        Existing callers, including MetaReasoner, continue receiving a list.
        Rich knowledge-state classification is exposed separately through
        classify_knowledge().
        """

        gaps = []

        thought = cognition_result.get(
            "thought",
            {}
        )

        if not thought.get(
            "memory_results"
        ):
            gaps.append(
                "retrieval reasoning"
            )

        if not thought.get(
            "query_concepts"
        ):
            gaps.append(
                "semantic understanding"
            )

        if not thought.get(
            "synthesis",
            {}
        ).get(
            "concepts"
        ):
            gaps.append(
                "knowledge synthesis"
            )

        return gaps

    # ------------------------------------------------------------------
    # KNOWLEDGE CLASSIFICATION
    # ------------------------------------------------------------------

    def classify_knowledge(
        self,
        cognition_result: dict,
    ) -> GapClassification:
        """
        Classify the knowledge state represented by an already-computed
        cognition result.

        IMPORTANT:
        - Does not perform retrieval.
        - Does not embed text.
        - Does not modify MemoryHub.
        - Does not approve learning.
        - Does not promote learning.
        - Does not replace CandidateEvaluator.

        The method deliberately treats semantic similarity as a relevance
        signal, not as proof of truth.
        """

        thought = cognition_result.get(
            "thought",
            {}
        )

        query = (
            thought.get("query")
            or cognition_result.get("query")
            or cognition_result.get("user_input")
            or ""
        )

        memory_results = (
            thought.get("memory_results")
            or []
        )

        if not isinstance(memory_results, list):
            memory_results = list(memory_results)

        signals = {
            "retrieved_count": len(memory_results),
            "semantic_similarity": None,
            "lexical_relevance": None,
            "retrieval_rank": None,
            "evidence_quality": None,
            "evaluation_confidence": None,
            "contradiction_signal": None,
        }

        evidence = []
        provenance = []
        reasoning = []

        # --------------------------------------------------------------
        # No retrieved knowledge
        # --------------------------------------------------------------

        if not memory_results:

            reasoning.append(
                "no_retrieved_knowledge_available"
            )

            return GapClassification(
                query=str(query),
                classification=self.MISSING,
                confidence=1.0,
                signals=signals,
                evidence=(),
                reasoning=tuple(reasoning),
                provenance=(),
            )

        # --------------------------------------------------------------
        # Normalize available signals
        # --------------------------------------------------------------

        best_similarity = None
        best_lexical = None
        best_rank = None

        contradiction_values = []
        evaluation_values = []
        evidence_values = []

        for index, result in enumerate(
            memory_results,
            start=1,
        ):

            if not isinstance(result, dict):
                continue

            similarity = self._number(
                result.get("similarity")
            )

            if similarity is None:
                similarity = self._number(
                    result.get("semantic_similarity")
                )

            if similarity is not None:
                if (
                    best_similarity is None
                    or similarity > best_similarity
                ):
                    best_similarity = similarity

            lexical = self._number(
                result.get("field_score")
            )

            if lexical is None:
                lexical = self._number(
                    result.get("lexical_relevance")
                )

            if lexical is not None:
                if (
                    best_lexical is None
                    or lexical > best_lexical
                ):
                    best_lexical = lexical

            evaluation_confidence = self._number(
                result.get("evaluation_confidence")
            )

            if evaluation_confidence is not None:
                evaluation_values.append(
                    evaluation_confidence
                )

            evidence_quality = self._number(
                result.get("evidence_quality_score")
            )

            if evidence_quality is not None:
                evidence_values.append(
                    evidence_quality
                )

            contradiction = self._number(
                result.get("contradiction_score")
            )

            if contradiction is not None:
                contradiction_values.append(
                    contradiction
                )

            # Keep a stable rank signal.
            if best_rank is None:
                best_rank = index

            # Preserve the retrieved evidence object rather than
            # inventing another evidence representation.
            evidence.append(result)

            # Preserve available provenance fields.
            provenance_item = {}

            for key in (
                "record_id",
                "candidate_id",
                "source_type",
                "source_url",
                "source_locator",
                "content_fingerprint",
                "evidence_ids",
            ):
                if key in result:
                    provenance_item[key] = result[key]

            record = result.get("record")

            if isinstance(record, dict):
                for key in (
                    "record_id",
                    "file_path",
                    "file_name",
                ):
                    if key in record:
                        provenance_item[key] = record[key]

            if provenance_item:
                provenance.append(
                    provenance_item
                )

        signals["semantic_similarity"] = best_similarity
        signals["lexical_relevance"] = best_lexical
        signals["retrieval_rank"] = best_rank

        if evidence_values:
            signals["evidence_quality"] = max(
                evidence_values
            )

        if evaluation_values:
            signals["evaluation_confidence"] = max(
                evaluation_values
            )

        if contradiction_values:
            signals["contradiction_signal"] = max(
                contradiction_values
            )

        # --------------------------------------------------------------
        # Contradiction has priority.
        #
        # Similarity cannot establish truth, therefore contradiction
        # information is never inferred from embedding similarity.
        # --------------------------------------------------------------

        contradiction = signals[
            "contradiction_signal"
        ]

        if (
            contradiction is not None
            and contradiction > 0
        ):
            reasoning.append(
                "existing_contradiction_signal_present"
            )

            confidence = self._classification_confidence(
                contradiction
            )

            return GapClassification(
                query=str(query),
                classification=self.CONFLICTING,
                confidence=confidence,
                signals=signals,
                evidence=tuple(evidence),
                reasoning=tuple(reasoning),
                provenance=tuple(provenance),
            )

        # --------------------------------------------------------------
        # Determine whether the retrieved material is merely relevant
        # or actually useful.
        #
        # These are intentionally conservative internal heuristics.
        # They are NOT treated as learned production thresholds.
        # --------------------------------------------------------------

        similarity = best_similarity

        if similarity is None:
            reasoning.append(
                "semantic_similarity_unavailable"
            )

            return GapClassification(
                query=str(query),
                classification=self.INSUFFICIENT,
                confidence=0.0,
                signals=signals,
                evidence=tuple(evidence),
                reasoning=tuple(reasoning),
                provenance=tuple(provenance),
            )

        # Strong semantic relevance.
        if similarity >= 0.75:

            reasoning.append(
                "strong_semantic_relevance"
            )

            if (
                signals["evaluation_confidence"]
                is not None
                and signals["evaluation_confidence"] >= 0.70
            ):
                reasoning.append(
                    "evaluation_confidence_supports_knowledge"
                )

                confidence = self._combine_confidence(
                    similarity,
                    signals["evaluation_confidence"],
                    signals["evidence_quality"],
                )

                return GapClassification(
                    query=str(query),
                    classification=self.SUFFICIENT,
                    confidence=confidence,
                    signals=signals,
                    evidence=tuple(evidence),
                    reasoning=tuple(reasoning),
                    provenance=tuple(provenance),
                )

            # Strong relevance without evaluation support is not enough
            # to claim that the knowledge is sufficient.
            reasoning.append(
                "semantic_relevance_without_sufficient_evaluation_support"
            )

            return GapClassification(
                query=str(query),
                classification=self.PARTIAL,
                confidence=self._classification_confidence(
                    similarity
                ),
                signals=signals,
                evidence=tuple(evidence),
                reasoning=tuple(reasoning),
                provenance=tuple(provenance),
            )

        # Moderate relevance.
        if similarity >= 0.40:

            reasoning.append(
                "moderate_semantic_relevance"
            )

            return GapClassification(
                query=str(query),
                classification=self.PARTIAL,
                confidence=self._classification_confidence(
                    similarity
                ),
                signals=signals,
                evidence=tuple(evidence),
                reasoning=tuple(reasoning),
                provenance=tuple(provenance),
            )

        # Weak retrieval is not proof of absence.
        reasoning.append(
            "retrieved_material_has_weak_semantic_relevance"
        )

        return GapClassification(
            query=str(query),
            classification=self.INSUFFICIENT,
            confidence=self._classification_confidence(
                1.0 - similarity
            ),
            signals=signals,
            evidence=tuple(evidence),
            reasoning=tuple(reasoning),
            provenance=tuple(provenance),
        )

    # ------------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------------

    @staticmethod
    def _number(value):
        try:
            if value is None:
                return None

            number = float(value)

            if number != number:
                return None

            return max(
                0.0,
                min(1.0, number),
            )
        except (
            TypeError,
            ValueError,
        ):
            return None

    @staticmethod
    def _classification_confidence(
        value: float,
    ) -> float:

        value = max(
            0.0,
            min(1.0, float(value)),
        )

        return round(
            value,
            4,
        )

    @staticmethod
    def _combine_confidence(
        similarity,
        evaluation_confidence,
        evidence_quality,
    ):

        values = [
            similarity,
            evaluation_confidence,
        ]

        if evidence_quality is not None:
            values.append(
                evidence_quality
            )

        confidence = sum(values) / len(values)

        return round(
            max(
                0.0,
                min(1.0, confidence),
            ),
            4,
        )
