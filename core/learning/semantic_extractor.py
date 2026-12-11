from __future__ import annotations

"""
Canonical semantic-learning adapter.

This module deliberately does NOT create a second learning engine.

It provides the missing boundary between normalized source material
and the Wave-1 KnowledgeCandidate/Evidence contract.

The existing LearningEngine remains the owner of the legacy semantic
learning implementation. This adapter reuses its LLM safety boundary
where available and converts the result into auditable candidates.

No candidate is promoted here.
No production code is modified here.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import re
from typing import Any, Iterable

from core.learning.knowledge_contract import Evidence, KnowledgeCandidate


@dataclass(frozen=True)
class SemanticExtraction:
    claim: str
    subject: str
    supporting_content: str
    extraction_confidence: float
    extraction_method: str = "legacy_learning_engine_llm_adapter"


class SemanticKnowledgeExtractor:
    """
    Thin convergence adapter for the existing LearningEngine.

    The adapter intentionally keeps extraction separate from:
      - evaluation
      - approval
      - persistence
      - evolution

    This prevents the canonical ingestion path from treating an LLM
    extraction as automatically trusted knowledge.
    """

    _NOISE = (
        "i cannot analyze",
        "insufficient information",
        "not enough context",
        "unable to determine",
    )

    _LOW_VALUE = (
        "reusable architecture",
        "scalable framework",
        "robust platform",
        "flexible architecture",
        "seamless integration",
        "dynamic architecture",
    )

    def __init__(self, llm_callable=None):
        self._llm_callable = llm_callable

    @staticmethod
    def _fingerprint(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @staticmethod
    def _candidate_id(claim: str, source_locator: str) -> str:
        material = f"{source_locator}|{claim}".encode("utf-8")
        digest = hashlib.sha256(material).hexdigest()[:20]
        return f"kc-{digest}"

    @staticmethod
    def _clean(value: Any) -> str:
        return str(value or "").strip()

    @classmethod
    def _valid_claim(cls, claim: str) -> bool:
        lowered = claim.lower()

        if len(claim.strip()) < 30:
            return False

        if any(pattern in lowered for pattern in cls._NOISE):
            return False

        if any(pattern in lowered for pattern in cls._LOW_VALUE):
            return False

        return True

    @staticmethod
    def _extract_bullets(text: str) -> list[str]:
        results: list[str] = []

        for raw in text.splitlines():
            line = raw.strip()

            if line.startswith("-"):
                line = line[1:].strip()
            elif re.match(r"^\d+[\.)]\s+", line):
                line = re.sub(r"^\d+[\.)]\s+", "", line).strip()
            else:
                continue

            if line:
                results.append(line)

        return results

    def _call_existing_llm(self, prompt: str) -> str:
        """
        Prefer an explicitly injected callable.

        Otherwise use the existing LearningEngine safety boundary.
        This is intentionally lazy so importing the canonical pipeline
        does not eagerly construct the legacy learning subsystem.
        """

        if self._llm_callable is not None:
            result = self._llm_callable(prompt)
            return self._clean(result)

        try:
            from core.learning_engine import LearningEngine

            engine = LearningEngine()
            method = getattr(engine, "_safe_learning_llm", None)

            if callable(method):
                return self._clean(method(prompt))
        except Exception:
            return ""

        return ""

    def extract(
        self,
        *,
        source_type: str,
        source_locator: str,
        source_url: str,
        title: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[KnowledgeCandidate, ...]:
        """
        Extract auditable knowledge candidates from normalized content.

        Each candidate gets its own Evidence object pointing back to the
        exact source content used for extraction.

        This method never stages or promotes knowledge.
        """

        content = self._clean(content)

        if not content:
            return ()

        # A legacy LearningEngine extraction is a prior/hint only.
        # It is NEVER evidence. The source content below remains the
        # authoritative grounding material for every candidate.
        legacy_extraction = str(
            (metadata or {}).get("legacy_extracted_lesson") or ""
        ).strip()

        # Bound the prior so metadata cannot expand the prompt without
        # limit. Empty/missing legacy extraction remains a normal path.
        legacy_extraction = legacy_extraction[:6000]
        prior_hint_block = (
            "PRIOR HINT (NON-EVIDENCE):\n"
            + (legacy_extraction or "(none supplied)")
        )

        # Keep the canonical extraction prompt deliberately focused.
        # The existing LearningEngine remains the source of the LLM safety
        # mechanism; this adapter adds the missing evidence contract.
        prompt = f"""
You are extracting engineering knowledge for Nexora AI OS.

Do not summarize.
Do not invent infrastructure.
Do not make claims that are not supported by the supplied source.

Return concrete implementation knowledge only.

For every useful finding:
- state one specific claim
- identify the subject
- use only mechanisms actually supported by the source
- avoid consultant language
- avoid generic statements

Return one finding per line using:

CLAIM: <specific supported claim>
SUBJECT: <subject>

LEGACY EXTRACTION — VERIFY AGAINST SOURCE:
{prior_hint_block}

The legacy extraction is only a prior/hint.
It is NOT evidence.
Use it only when the supplied SOURCE supports it.
Discard, correct, or ignore any legacy finding that is not supported
by the SOURCE.

SOURCE:
{content[:18000]}
""".strip()

        raw = self._call_existing_llm(prompt)

        if not raw:
            return ()

        lines = raw.splitlines()
        pairs: list[tuple[str, str]] = []

        current_claim = ""
        current_subject = ""

        for raw_line in lines:
            line = raw_line.strip()

            if line.upper().startswith("CLAIM:"):
                if current_claim:
                    pairs.append((current_claim, current_subject))

                current_claim = line.split(":", 1)[1].strip()
                current_subject = ""

            elif line.upper().startswith("SUBJECT:"):
                current_subject = line.split(":", 1)[1].strip()

        if current_claim:
            pairs.append((current_claim, current_subject))

        # Conservative fallback for older LLM output that returns bullets.
        if not pairs:
            for bullet in self._extract_bullets(raw):
                if self._valid_claim(bullet):
                    pairs.append((bullet, title or source_type))

        results: list[KnowledgeCandidate] = []
        seen_claim_keys: set[str] = set()

        content_fingerprint = self._fingerprint(content)
        acquired_at = datetime.now(timezone.utc).isoformat()

        for claim, subject in pairs:
            claim = self._clean(claim)
            subject = self._clean(subject) or title or source_type

            if not self._valid_claim(claim):
                continue

            # Deterministic semantic deduplication.
            #
            # The LLM may emit the same finding repeatedly. Candidate identity
            # is source + claim, so repeated normalized claims must not create
            # multiple KnowledgeCandidate records.
            claim_key = claim.casefold()
            claim_key = claim_key.replace("`", "")
            claim_key = " ".join(claim_key.split())

            if not claim_key:
                continue

            if claim_key in seen_claim_keys:
                continue

            seen_claim_keys.add(claim_key)

            # Evidence deliberately contains the actual source material
            # used for extraction. This is the grounding boundary.
            evidence = Evidence(
                evidence_id=(
                    "ev-"
                    + hashlib.sha256(
                        f"{source_locator}|{claim}|{content_fingerprint}".encode(
                            "utf-8"
                        )
                    ).hexdigest()[:24]
                ),
                source_type=source_type,
                source_locator=source_locator,
                source_url=source_url,
                content_fingerprint=content_fingerprint,
                acquired_at=acquired_at,
                extraction_method="legacy_learning_engine_llm_adapter",
                supporting_content=content[:12000],
                extraction_span=None,
                metadata=dict(metadata or {}),
            )

            candidate = KnowledgeCandidate(
                candidate_id=self._candidate_id(claim, source_locator),
                claim=claim,
                subject=subject,
                evidence=(evidence,),
                source_type=source_type,
                source_locator=source_locator,
                source_url=source_url,
                content_fingerprint=content_fingerprint,
                acquired_at=acquired_at,
                extraction_method="legacy_learning_engine_llm_adapter",
                extraction_confidence=0.70,
                metadata={
                    **dict(metadata or {}),
                    "title": title,
                    "adapter": "semantic_knowledge_extractor",
                },
                status="candidate",
            )

            results.append(candidate)

        return tuple(results)
