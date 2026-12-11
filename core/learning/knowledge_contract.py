"""
Canonical learning contracts.

Wave 1 establishes the boundary between:
    source material
        -> evidence
        -> knowledge candidate
        -> evaluation

This module contains data contracts only.
It does not perform extraction, evaluation, persistence,
promotion, or mutation.

Design rules:
- Every KnowledgeCandidate must carry provenance.
- Evidence is source-grounded and immutable in meaning.
- Confidence is represented as 0.0 .. 1.0 here.
- EvaluationResult is separate from extraction confidence.
- External callers may serialize these contracts to dicts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import uuid4


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _required_text(value: Any, field_name: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"{field_name} must not be empty.")
    return text


@dataclass(frozen=True)
class Evidence:
    """
    Source-grounded support for a knowledge candidate.

    extraction_span is intentionally optional because some
    source adapters cannot provide precise character offsets.
    supporting_content must still identify the actual source
    material supporting the claim.
    """

    evidence_id: str
    source_type: str
    source_locator: str
    source_url: str | None = None
    content_fingerprint: str | None = None
    acquired_at: str = field(default_factory=_utc_now)
    extraction_method: str = ""
    supporting_content: str = ""
    extraction_span: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "evidence_id",
            _required_text(self.evidence_id, "evidence_id"),
        )
        object.__setattr__(
            self,
            "source_type",
            _required_text(self.source_type, "source_type"),
        )
        object.__setattr__(
            self,
            "source_locator",
            _required_text(self.source_locator, "source_locator"),
        )
        object.__setattr__(
            self,
            "supporting_content",
            _required_text(
                self.supporting_content,
                "supporting_content",
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class KnowledgeCandidate:
    """
    Canonical semantic learning candidate.

    A candidate is NOT durable knowledge.

    It must first be:
        extracted
        evidenced
        evaluated

    before MemoryHub staging/promotion can accept it as reusable
    knowledge.
    """

    candidate_id: str
    claim: str
    subject: str
    evidence: tuple[Evidence, ...]
    source_type: str
    source_locator: str
    source_url: str | None = None
    content_fingerprint: str | None = None
    acquired_at: str = field(default_factory=_utc_now)
    extraction_method: str = ""
    extraction_confidence: float = 0.0
    metadata: Mapping[str, Any] = field(default_factory=dict)
    status: str = "candidate"

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "candidate_id",
            _required_text(self.candidate_id, "candidate_id"),
        )
        object.__setattr__(
            self,
            "claim",
            _required_text(self.claim, "claim"),
        )
        object.__setattr__(
            self,
            "subject",
            _required_text(self.subject, "subject"),
        )
        object.__setattr__(
            self,
            "source_type",
            _required_text(self.source_type, "source_type"),
        )
        object.__setattr__(
            self,
            "source_locator",
            _required_text(
                self.source_locator,
                "source_locator",
            ),
        )

        if not self.evidence:
            raise ValueError(
                "KnowledgeCandidate requires at least one evidence item."
            )

        if not 0.0 <= float(self.extraction_confidence) <= 1.0:
            raise ValueError(
                "extraction_confidence must be between 0.0 and 1.0."
            )

        evidence_ids = [
            evidence.evidence_id
            for evidence in self.evidence
        ]

        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError(
                "KnowledgeCandidate evidence IDs must be unique."
            )

    @classmethod
    def create(
        cls,
        *,
        claim: str,
        subject: str,
        evidence: list[Evidence] | tuple[Evidence, ...],
        source_type: str,
        source_locator: str,
        source_url: str | None = None,
        content_fingerprint: str | None = None,
        acquired_at: str | None = None,
        extraction_method: str = "",
        extraction_confidence: float = 0.0,
        metadata: Mapping[str, Any] | None = None,
    ) -> "KnowledgeCandidate":
        return cls(
            candidate_id=f"kc-{uuid4().hex}",
            claim=claim,
            subject=subject,
            evidence=tuple(evidence),
            source_type=source_type,
            source_locator=source_locator,
            source_url=source_url,
            content_fingerprint=content_fingerprint,
            acquired_at=acquired_at or _utc_now(),
            extraction_method=extraction_method,
            extraction_confidence=extraction_confidence,
            metadata=dict(metadata or {}),
        )

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        return tuple(
            evidence.evidence_id
            for evidence in self.evidence
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = [
            evidence.to_dict()
            for evidence in self.evidence
        ]
        data["evidence_ids"] = list(self.evidence_ids)
        return data


# Backward/semantic naming convenience.
KnowledgeEvidence = Evidence
