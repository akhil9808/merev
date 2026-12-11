from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Callable, Mapping, Sequence
import re


@dataclass(frozen=True)
class FactSpec:
    name: str
    positive_patterns: tuple[str, ...]
    negative_patterns: tuple[str, ...] = ()
    weight: float = 1.0


@dataclass(frozen=True)
class FactResult:
    name: str
    state: str
    matched_positive: tuple[str, ...] = ()
    matched_negative: tuple[str, ...] = ()
    weight: float = 1.0


class SemanticCompletenessEngine:
    """
    Isolated RECON semantic completeness reference implementation.

    This module is NOT connected to production Nexora.

    Fact support is authoritative for completeness/conflict.
    Embedding similarity and lexical relevance are supporting signals.

    Classification:

      missing
          No source facts are supported.

      insufficient
          Some source facts are supported, but the evidence is too
          limited to establish the proposition.

      partial
          A substantial subset is supported, but required facts remain.

      sufficient
          Every required fact is supported.

      conflicting
          One or more required facts are explicitly contradicted.

    No production thresholds are selected here.
    """

    def __init__(
        self,
        fact_specs: Sequence[FactSpec],
        embedding_similarity: Callable[[str, str], float] | None = None,
    ):
        self.fact_specs = tuple(fact_specs)
        self.embedding_similarity = embedding_similarity

    @staticmethod
    def _normalise(text: str) -> str:
        return re.sub(r"\s+", " ", text.lower().strip())

    @classmethod
    def _lexical_relevance(
        cls,
        source: str,
        candidate: str,
    ) -> float:
        source_tokens = {
            token
            for token in re.findall(
                r"[a-z0-9_]+",
                cls._normalise(source),
            )
            if len(token) > 2
        }

        candidate_tokens = {
            token
            for token in re.findall(
                r"[a-z0-9_]+",
                cls._normalise(candidate),
            )
            if len(token) > 2
        }

        if not source_tokens:
            return 0.0

        return (
            len(source_tokens & candidate_tokens)
            / len(source_tokens)
        )

    @classmethod
    def _match_patterns(
        cls,
        text: str,
        patterns: Sequence[str],
    ) -> tuple[str, ...]:
        normalized = cls._normalise(text)
        matches = []

        for pattern in patterns:
            try:
                if re.search(pattern, normalized):
                    matches.append(pattern)
            except re.error:
                if pattern.lower() in normalized:
                    matches.append(pattern)

        return tuple(matches)

    @classmethod
    def _negative_scope_kind(
        cls,
        text: str,
        positive_pattern: str,
        negative_pattern: str,
    ) -> str:
        """
        Determine whether a matched negative expression means:

        - ABSENT: the text says the fact is not described/mentioned/provided.
        - CONTRADICTED: the text denies the existence/validity of the fact.
        - UNKNOWN: do not infer special semantics.
        """

        normalized = cls._normalise(text)

        # Explicit information/description omission.
        omission_patterns = (
            r"\bdoes\s+not\s+describe\b",
            r"\bdoesn't\s+describe\b",
            r"\bdo\s+not\s+describe\b",
            r"\bdon't\s+describe\b",
            r"\bdoes\s+not\s+mention\b",
            r"\bdoesn't\s+mention\b",
            r"\bdo\s+not\s+mention\b",
            r"\bdon't\s+mention\b",
            r"\bdoes\s+not\s+state\b",
            r"\bdoesn't\s+state\b",
            r"\bdo\s+not\s+state\b",
            r"\bdon't\s+state\b",
            r"\bdoes\s+not\s+report\b",
            r"\bdoesn't\s+report\b",
            r"\bdo\s+not\s+report\b",
            r"\bdon't\s+report\b",
            r"\bomits?\b",
            r"\bwithout\s+(?:describing|mentioning|stating|reporting)\b",
        )

        for pattern in omission_patterns:
            try:
                if re.search(pattern, normalized):
                    return "ABSENT"
            except re.error:
                if pattern.lower() in normalized:
                    return "ABSENT"

        # Explicit existence/validity negation.
        contradiction_patterns = (
            r"\bdoes\s+not\s+have\b",
            r"\bdoesn't\s+have\b",
            r"\bdo\s+not\s+have\b",
            r"\bdon't\s+have\b",
            r"\bhas\s+no\b",
            r"\bhave\s+no\b",
            r"\bthere\s+are\s+no\b",
            r"\bthere\s+is\s+no\b",
            r"\bdoes\s+not\s+contain\b",
            r"\bdoesn't\s+contain\b",
            r"\bdo\s+not\s+contain\b",
            r"\bdon't\s+contain\b",
            r"\bdoes\s+not\s+support\b",
            r"\bdoesn't\s+support\b",
            r"\bdo\s+not\s+support\b",
            r"\bdon't\s+support\b",
        )

        for pattern in contradiction_patterns:
            try:
                if re.search(pattern, normalized):
                    return "CONTRADICTED"
            except re.error:
                if pattern.lower() in normalized:
                    return "CONTRADICTED"

        # Preserve the legacy negative-pattern semantics when the contract
        # explicitly supplies a negative pattern but the sentence does not
        # expose an information-omission scope.
        if negative_pattern:
            return "CONTRADICTED"

        return "UNKNOWN"

    def inspect_facts(
        self,
        candidate: str,
    ) -> list[FactResult]:
        results = []

        for spec in self.fact_specs:

            positive = self._match_patterns(
                candidate,
                spec.positive_patterns,
            )

            negative = self._match_patterns(
                candidate,
                spec.negative_patterns,
            )

            # ---------------------------------------------------------------
            # Scope-aware polarity:
            #
            # If a positive fact phrase is present inside an explicit
            # information-omission statement ("does not describe X",
            # "omits X", etc.), it must not be treated as support.
            #
            # The negative pattern remains evidence that the candidate does
            # not provide the required fact.
            # ---------------------------------------------------------------

            omission_scope = False

            normalized_candidate = self._normalise(
                candidate
            )

            omission_markers = (
                r"\bdoes\s+not\s+describe\b",
                r"\bdoesn't\s+describe\b",
                r"\bdo\s+not\s+describe\b",
                r"\bdon't\s+describe\b",
                r"\bdoes\s+not\s+mention\b",
                r"\bdoesn't\s+mention\b",
                r"\bdo\s+not\s+mention\b",
                r"\bdon't\s+mention\b",
                r"\bomits?\b",
            )

            for marker in omission_markers:
                try:
                    if re.search(marker, normalized_candidate):
                        omission_scope = True
                        break
                except re.error:
                    if marker.lower() in normalized_candidate:
                        omission_scope = True
                        break

            if negative and omission_scope:
                state = "ABSENT"

            elif negative:
                state = "CONTRADICTED"

            elif positive:
                state = "SUPPORTED"

            else:
                state = "ABSENT"

            results.append(
                FactResult(
                    name=spec.name,
                    state=state,
                    matched_positive=positive,
                    matched_negative=negative,
                    weight=spec.weight,
                )
            )

        return results

    def classify(
        self,
        source: str,
        candidate: str,
        *,
        provenance: Sequence[str] = (),
        evidence: Sequence[str] = (),
        external_signals: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:

        source = str(source or "")
        candidate = str(candidate or "")

        if not source.strip() or not candidate.strip():
            return {
                "classification": "missing",
                "confidence": 1.0,
                "signals": {
                    "semantic_similarity": None,
                    "lexical_relevance": 0.0,
                    "fact_coverage": 0.0,
                    "absent_fact_count": len(self.fact_specs),
                    "contradicted_fact_count": 0,
                },
                "missing_facts": [
                    spec.name for spec in self.fact_specs
                ],
                "contradicted_facts": [],
                "reasoning": [
                    "Source or candidate claim is empty."
                ],
                "evidence": list(evidence),
                "provenance": list(provenance),
                "facts": [],
            }

        fact_results = self.inspect_facts(source)

        total_weight = (
            sum(spec.weight for spec in self.fact_specs)
            or 1.0
        )

        supported_weight = sum(
            fact.weight
            for fact in fact_results
            if fact.state == "SUPPORTED"
        )

        absent = [
            fact.name
            for fact in fact_results
            if fact.state == "ABSENT"
        ]

        contradicted = [
            fact.name
            for fact in fact_results
            if fact.state == "CONTRADICTED"
        ]

        coverage = supported_weight / total_weight

        lexical = self._lexical_relevance(
            source,
            candidate,
        )

        similarity = None

        if self.embedding_similarity is not None:
            similarity = float(
                self.embedding_similarity(
                    source,
                    candidate,
                )
            )

        signals = {
            "semantic_similarity": similarity,
            "lexical_relevance": lexical,
            "fact_coverage": coverage,
            "absent_fact_count": len(absent),
            "contradicted_fact_count": len(contradicted),
        }

        if external_signals:
            signals.update(dict(external_signals))

        reasoning = []

        if contradicted:
            classification = "conflicting"
            reasoning.append(
                "One or more required facts are explicitly contradicted."
            )

        elif coverage >= 1.0:
            classification = "sufficient"
            reasoning.append(
                "All required facts are supported by the candidate."
            )

        elif coverage <= 0.0:
            classification = "missing"
            reasoning.append(
                "The candidate does not support any required "
                "source facts."
            )

        elif coverage < 0.5:
            classification = "insufficient"
            reasoning.append(
                "The candidate contains some source-related facts, "
                "but not enough to establish the source proposition."
            )

        else:
            classification = "partial"
            reasoning.append(
                "The candidate supports a substantial subset of "
                "required facts, but one or more remain absent."
            )

        if absent:
            reasoning.append(
                "Missing facts: " + ", ".join(absent)
            )

        if similarity is not None:
            reasoning.append(
                "Semantic similarity is supporting evidence only; "
                "it cannot override fact absence or contradiction."
            )

        confidence = coverage

        if contradicted:
            confidence = max(
                confidence,
                len(contradicted)
                / max(len(self.fact_specs), 1),
            )

        return {
            "classification": classification,
            "confidence": round(float(confidence), 6),
            "signals": signals,
            "missing_facts": absent,
            "contradicted_facts": contradicted,
            "reasoning": reasoning,
            "evidence": list(evidence),
            "provenance": list(provenance),
            "facts": [
                asdict(fact)
                for fact in fact_results
            ],
        }


def build_toolregistry_contract() -> list[FactSpec]:
    """
    Five-fact contract for the controlled ToolRegistry proposition.

      1. subject
      2. operation
      3. runtime_context
      4. mechanism
      5. output
    """

    return [
        FactSpec(
            name="subject",
            positive_patterns=(
                r"\btoolregistry\b",
            ),
            negative_patterns=(
                r"\b(?:not|does not|doesn't|never)"
                r"\s+toolregistry\b",
            ),
        ),

        FactSpec(
            name="operation",
            positive_patterns=(
                r"\bresolv(?:e|es|ed|ing)\b",
            ),
            negative_patterns=(
                r"\b(?:does not|doesn't|never)"
                r"\s+resolv(?:e|es|ed|ing)\b",
            ),
        ),

        FactSpec(
            name="runtime_context",
            positive_patterns=(
                r"\bat\s+runtime\b",
                r"\bruntime\b",
            ),
            negative_patterns=(
                r"\bnot\s+(?:at\s+)?runtime\b",
                r"\bwithout\s+(?:a\s+)?runtime\b",
            ),
        ),

        FactSpec(
            name="mechanism",
            positive_patterns=(
                r"\bcapability\s+name\b",
                r"\bname\s+in\s+(?:its\s+)?registry\b",
                r"\blook(?:s|ing)?\s+up\b"
                r".*\bcapability\b",
                r"\bregistry\b",
            ),
            negative_patterns=(
                r"\b(?:does not|doesn't|never)"
                r"\s+(?:look(?:s|ing)?\s+up|use)\b"
                r".*\bregistry\b",
            ),
        ),

        FactSpec(
            name="output",
            positive_patterns=(
                r"\breturn(?:s|ed|ing)?\b"
                r".*\bregistered\s+tool\b",
                r"\breturn(?:s|ed|ing)?\b"
                r".*\btool\s+implementation\b",
                r"\bregistered\s+tool\s+implementation\b",
            ),
            negative_patterns=(
                r"\b(?:does not|doesn't|never)"
                r"\s+return\b",
                r"\breturn(?:s|ed|ing)?\b"
                r".*\b(?:different|unregistered|wrong)\s+tool\b",
            ),
        ),
    ]
