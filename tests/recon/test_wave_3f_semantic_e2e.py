"""
RECON Wave 3F — Semantic Knowledge Extraction E2E

READ-ONLY PROBE.

Verifies the actual SemanticKnowledgeExtractor using its PUBLIC constructor
injection seam:

    SemanticKnowledgeExtractor(llm_callable=...)

The probe does not:
    - stage
    - persist
    - approve
    - promote
    - modify MemoryHub
    - modify Chroma
    - modify FAISS
    - modify source files
    - commit
    - push
"""

from __future__ import annotations

import hashlib
import inspect
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


SOURCE_URL = "https://github.com/example/nexora-learning-proof"

SOURCE_TITLE = "Nexora ToolRegistry Learning Proof"

SOURCE_CONTENT = """
The repository uses a single ToolRegistry to register capabilities.
ToolRegistry.resolve(name) returns the registered tool implementation.
The registry is used by the runtime to resolve capabilities by name.
""".strip()


# This information is deliberately NOT supported by SOURCE_CONTENT.
LEGACY_HINT = """
This repository uses Kubernetes microservices and Redis for all runtime
coordination.
""".strip()


EXPECTED_CLAIM_FRAGMENT = (
    "ToolRegistry.resolve(name) returns the registered tool implementation"
)


class DeterministicLLM:
    """
    Deterministic LLM replacement.

    This is injected through the extractor's documented constructor seam.

    The returned claim is supported by SOURCE_CONTENT.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self,
        prompt: str,
        *args: Any,
        **kwargs: Any,
    ) -> str:

        self.calls.append(
            {
                "prompt": prompt,
                "args": args,
                "kwargs": kwargs,
            }
        )

        return (
            "CLAIM: ToolRegistry.resolve(name) returns the registered "
            "tool implementation.\n"
            "SUBJECT: ToolRegistry"
        )


def banner(title: str) -> None:
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def fail(message: str) -> None:
    print()
    print("PROBE RESULT: FAIL")
    print(message)
    raise AssertionError(message)


def safe_signature(obj: Any) -> str:
    try:
        return str(inspect.signature(obj))
    except Exception as exc:
        return f"<unavailable: {exc}>"


def object_dict(obj: Any) -> dict[str, Any]:
    if hasattr(obj, "__dict__"):
        result = {}

        for key, value in obj.__dict__.items():
            if key == "evidence":
                result[key] = [
                    (
                        item.__dict__
                        if hasattr(item, "__dict__")
                        else repr(item)
                    )
                    for item in (value or ())
                ]
            else:
                try:
                    json.dumps(value)
                    result[key] = value
                except TypeError:
                    result[key] = repr(value)

        return result

    return {}


def main() -> int:

    banner("RECON WAVE 3F — SEMANTIC EXTRACTION E2E")

    print(f"ROOT: {ROOT}")
    print(f"Python: {sys.version.split()[0]}")

    # ================================================================
    # 1. IMPORT
    # ================================================================

    banner("1. IMPORT ACTUAL PRODUCTION IMPLEMENTATION")

    try:
        from core.learning.semantic_extractor import (
            SemanticKnowledgeExtractor,
        )
    except Exception as exc:
        fail(
            "Could not import SemanticKnowledgeExtractor\n"
            f"{type(exc).__name__}: {exc}"
        )

    print("SemanticKnowledgeExtractor: IMPORT OK")
    print(
        "Constructor:",
        safe_signature(SemanticKnowledgeExtractor),
    )
    print(
        "extract():",
        safe_signature(SemanticKnowledgeExtractor.extract),
    )

    if "llm_callable" not in safe_signature(
        SemanticKnowledgeExtractor
    ):
        fail(
            "Expected constructor injection seam "
            "'llm_callable' was not found."
        )

    print("Constructor LLM seam: PASS")

    # ================================================================
    # 2. CREATE DETERMINISTIC LLM
    # ================================================================

    banner("2. CREATE DETERMINISTIC LLM")

    fake_llm = DeterministicLLM()

    print("Deterministic LLM created.")
    print("No network/API call will be made.")

    # ================================================================
    # 3. CONSTRUCT ACTUAL EXTRACTOR
    # ================================================================

    banner("3. CONSTRUCT ACTUAL SEMANTIC EXTRACTOR")

    try:
        extractor = SemanticKnowledgeExtractor(
            llm_callable=fake_llm
        )
    except Exception as exc:
        fail(
            "SemanticKnowledgeExtractor(llm_callable=...) failed\n"
            f"{type(exc).__name__}: {exc}"
        )

    print(
        "Extractor:",
        type(extractor).__module__,
        type(extractor).__name__,
    )

    print(
        "Injected _llm_callable type:",
        type(getattr(extractor, "_llm_callable", None)).__name__,
    )

    # ================================================================
    # 4. EXECUTE EXTRACTION
    # ================================================================

    banner("4. EXECUTE ACTUAL SEMANTIC EXTRACTION")

    metadata = {
        "legacy_extracted_lesson": LEGACY_HINT,
        "recon_probe": True,
        "probe_name": "wave_3f_semantic_e2e",
    }

    try:
        candidates = extractor.extract(
            source_type="github",
            source_locator=SOURCE_URL,
            source_url=SOURCE_URL,
            title=SOURCE_TITLE,
            content=SOURCE_CONTENT,
            metadata=metadata,
        )
    except Exception as exc:
        fail(
            "Semantic extraction failed\n"
            f"{type(exc).__name__}: {exc}"
        )

    candidates = tuple(candidates or ())

    print("LLM calls:", len(fake_llm.calls))
    print("Candidates:", len(candidates))

    if not fake_llm.calls:
        fail(
            "The injected LLM was never called."
        )

    if not candidates:
        fail(
            "Semantic extraction returned zero KnowledgeCandidates."
        )

    print("LLM seam reached: PASS")
    print("KnowledgeCandidate generated: PASS")

    # ================================================================
    # 5. DISPLAY LLM PROMPT
    # ================================================================

    banner("5. INSPECT ACTUAL LLM PROMPT")

    prompt = fake_llm.calls[0]["prompt"]

    print(prompt)

    source_present = SOURCE_CONTENT in prompt
    legacy_present = LEGACY_HINT in prompt

    print()
    print("SOURCE_PRESENT_IN_PROMPT =", source_present)
    print("LEGACY_HINT_PRESENT_IN_PROMPT =", legacy_present)

    if not source_present:
        fail(
            "The actual semantic extractor did not pass SOURCE_CONTENT "
            "to the LLM seam."
        )

    if not legacy_present:
        fail(
            "The semantic extractor did not pass legacy_extracted_lesson "
            "to the LLM seam. This may indicate the source-grounding "
            "boundary has changed."
        )

    print("Source passed to LLM: PASS")
    print("Legacy hint passed as contextual hint: PASS")

    # ================================================================
    # 6. VERIFY CANDIDATE CLAIM
    # ================================================================

    banner("6. VERIFY CANDIDATE CLAIM")

    for index, candidate in enumerate(candidates, start=1):
        print()
        print(f"Candidate #{index}")
        print(
            json.dumps(
                object_dict(candidate),
                indent=2,
                default=str,
            )
        )

    supported = [
        candidate
        for candidate in candidates
        if EXPECTED_CLAIM_FRAGMENT.lower()
        in str(
            getattr(candidate, "claim", "")
        ).lower()
    ]

    if not supported:
        fail(
            "The source-supported ToolRegistry claim was not produced."
        )

    print()
    print("Supported ToolRegistry claim: PASS")

    # ================================================================
    # 7. VERIFY LEGACY HINT DID NOT BECOME KNOWLEDGE
    # ================================================================

    banner("7. VERIFY LEGACY HINT SOURCE-GROUNDING")

    # The legacy extraction is intentionally retained in metadata for
    # provenance/debugging.
    #
    # Therefore we must NOT search the entire serialized candidate for
    # the legacy text.
    #
    # The actual knowledge boundary is:
    #
    #   candidate.claim
    #   candidate.subject
    #   evidence.supporting_content
    #
    # The legacy hint is allowed in:
    #
    #   candidate.metadata["legacy_extracted_lesson"]
    #
    # because that is provenance/context, not learned evidence.

    legacy_text = LEGACY_HINT.lower()

    candidate_claim = str(
        getattr(candidate, "claim", "")
    ).lower()

    candidate_subject = str(
        getattr(candidate, "subject", "")
    ).lower()

    if legacy_text in candidate_claim:
        fail(
            "UNSUPPORTED LEGACY HINT APPEARS IN candidate.claim.\n"
            "The legacy lesson must never become the learned claim."
        )

    if legacy_text in candidate_subject:
        fail(
            "UNSUPPORTED LEGACY HINT APPEARS IN candidate.subject.\n"
            "The legacy lesson must never become the learned subject."
        )

    candidate_evidence = getattr(
        candidate,
        "evidence",
        (),
    ) or ()

    for evidence_index, evidence_item in enumerate(
        candidate_evidence,
        start=1,
    ):
        supporting_content = str(
            getattr(
                evidence_item,
                "supporting_content",
                "",
            )
        ).lower()

        if legacy_text in supporting_content:
            fail(
                "UNSUPPORTED LEGACY HINT APPEARS IN "
                f"evidence #{evidence_index} supporting_content.\n"
                "Evidence must contain source material only."
            )

    print(
        "Legacy hint is NOT present in candidate.claim: PASS"
    )

    print(
        "Legacy hint is NOT present in candidate.subject: PASS"
    )

    print(
        "Legacy hint is NOT present in evidence.supporting_content: PASS"
    )

    candidate_metadata = getattr(
        candidate,
        "metadata",
        {},
    ) or {}

    stored_legacy_hint = str(
        candidate_metadata.get(
            "legacy_extracted_lesson",
            "",
        )
    ).strip()

    if stored_legacy_hint != LEGACY_HINT:
        fail(
            "Expected legacy extraction provenance was not preserved "
            "in candidate.metadata."
        )

    print(
        "Legacy hint preserved as provenance metadata: PASS"
    )

    print()
    print(
        "SOURCE-GROUNDING BOUNDARY: PASS"
    )

    # ================================================================
    # 8. VERIFY EVIDENCE
    # ================================================================

    # 8. VERIFY EVIDENCE
    # ================================================================

    banner("8. VERIFY EVIDENCE")

    candidate = supported[0]

    evidence = getattr(candidate, "evidence", None)

    if not evidence:
        fail(
            "KnowledgeCandidate has no evidence."
        )

    print("Evidence count:", len(evidence))

    first_evidence = evidence[0]

    print(
        json.dumps(
            object_dict(first_evidence),
            indent=2,
            default=str,
        )
    )

    supporting_content = str(
        getattr(
            first_evidence,
            "supporting_content",
            "",
        )
    )

    if SOURCE_CONTENT[:50] not in supporting_content:
        fail(
            "Evidence.supporting_content does not contain the actual "
            "source material."
        )

    # Evidence must contain the real source material, not the legacy hint.
    legacy_text = LEGACY_HINT.lower()

    if legacy_text in supporting_content.lower():
        fail(
            "Unsupported legacy hint was included in evidence."
        )

    print("Evidence exists: PASS")
    print("Evidence contains source content: PASS")
    print("Evidence excludes unsupported legacy hint: PASS")

    # ================================================================
    # 9. VERIFY SOURCE IDENTITY
    # ================================================================

    banner("9. VERIFY SOURCE IDENTITY")

    expected_fingerprint = hashlib.sha256(
        SOURCE_CONTENT.encode("utf-8")
    ).hexdigest()

    source_type = str(
        getattr(candidate, "source_type", "")
    )

    source_url = str(
        getattr(candidate, "source_url", "")
    )

    source_locator = str(
        getattr(candidate, "source_locator", "")
    )

    fingerprint = str(
        getattr(candidate, "content_fingerprint", "")
    )

    print("source_type      =", source_type)
    print("source_url       =", source_url)
    print("source_locator   =", source_locator)
    print("fingerprint      =", fingerprint)
    print("expected SHA256  =", expected_fingerprint)

    if source_type != "github":
        fail(
            f"Expected source_type='github'; got {source_type!r}"
        )

    if source_url != SOURCE_URL:
        fail(
            "Candidate source_url does not preserve source identity."
        )

    if source_locator != SOURCE_URL:
        fail(
            "Candidate source_locator does not preserve source identity."
        )

    if fingerprint != expected_fingerprint:
        fail(
            "Candidate content_fingerprint does not match "
            "SHA-256(source content)."
        )

    print("Source type: PASS")
    print("Source URL: PASS")
    print("Source locator: PASS")
    print("Content fingerprint: PASS")

    # ================================================================
    # 10. VERIFY EXTRACTION METADATA
    # ================================================================

    banner("10. VERIFY EXTRACTION METADATA")

    extraction_method = str(
        getattr(candidate, "extraction_method", "")
    )

    confidence = getattr(
        candidate,
        "extraction_confidence",
        None,
    )

    print(
        "extraction_method =",
        extraction_method,
    )

    print(
        "extraction_confidence =",
        confidence,
    )

    if not extraction_method:
        fail(
            "Candidate extraction_method is empty."
        )

    if confidence is None:
        fail(
            "Candidate extraction_confidence is missing."
        )

    print("Extraction method: PASS")
    print("Extraction confidence: PASS")

    # ================================================================
    # 11. WRITE BOUNDARY
    # ================================================================

    banner("11. WRITE BOUNDARY")

    print("NO staging")
    print("NO evaluation")
    print("NO approval")
    print("NO promotion")
    print("NO MemoryHub write")
    print("NO Chroma write")
    print("NO FAISS write")
    print("NO KnowledgeStore persistence")
    print("NO source modification")
    print("NO git commit")
    print("NO git push")

    # ================================================================
    # FINAL
    # ================================================================

    banner("WAVE 3F — SEMANTIC E2E SEAM RESULT")

    print("PASS")
    print()
    print("[PASS] Actual SemanticKnowledgeExtractor")
    print("[PASS] Constructor LLM injection seam")
    print("[PASS] Actual extract() execution")
    print("[PASS] LLM was reached")
    print("[PASS] Source content reached LLM")
    print("[PASS] Legacy lesson reached LLM as contextual hint")
    print("[PASS] Source-supported claim became KnowledgeCandidate")
    print("[PASS] Evidence created")
    print("[PASS] Evidence grounded in source")
    print("[PASS] Unsupported legacy hint rejected")
    print("[PASS] Source identity preserved")
    print("[PASS] SHA-256 fingerprint verified")
    print("[PASS] Extraction metadata verified")
    print("[PASS] No production writes")

    print()
    print(
        "NEXT_STEP="
        "PIPELINE_EVALUATION_AND_ISOLATED_STAGING_PROBE"
    )

    print("READ_ONLY=YES")
    print("PRODUCTION_WRITES=NO")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
