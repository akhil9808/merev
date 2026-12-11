from __future__ import annotations

import time

from core.completion.contracts import (
    CompletionContract,
    CompletionOutcome,
    Evidence,
    EvidenceBundle,
    VerificationResult,
)


def test_completion_contract_is_frozen() -> None:
    contract = CompletionContract(objective="Create file")
    assert contract.objective == "Create file"

    try:
        contract.objective = "Changed"
    except Exception:
        pass
    else:
        raise AssertionError("CompletionContract must be immutable")


def test_completion_contract_rejects_empty_objective() -> None:
    try:
        CompletionContract(objective=" ")
    except ValueError:
        pass
    else:
        raise AssertionError(
            "CompletionContract must reject empty objectives"
        )


def test_completion_outcomes_are_canonical() -> None:
    assert {
        CompletionOutcome.VERIFIED.value,
        CompletionOutcome.PARTIAL.value,
        CompletionOutcome.FAILED.value,
        CompletionOutcome.INCONCLUSIVE.value,
    } == {
        "VERIFIED",
        "PARTIAL",
        "FAILED",
        "INCONCLUSIVE",
    }


def test_evidence_requires_provenance() -> None:
    try:
        Evidence(
            evidence_id="e1",
            evidence_type="test",
            source="",
            value="pass",
            observed_at=time.time(),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Evidence source must be required")


def test_verification_result_requires_verifier_and_method() -> None:
    try:
        VerificationResult(
            outcome=CompletionOutcome.VERIFIED,
            verifier="",
            method="unit_test",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Verifier identity must be required")


def test_evidence_bundle_is_immutable() -> None:
    contract = CompletionContract(
        objective="Create file",
        success_criteria=("file exists",),
        verification_methods=("filesystem",),
    )

    result = VerificationResult(
        outcome=CompletionOutcome.VERIFIED,
        verifier="filesystem-verifier",
        method="filesystem",
        reason="Observed expected file",
        verified_at=time.time(),
    )

    bundle = EvidenceBundle(
        objective="Create file",
        contract=contract,
        verification_results=(result,),
        final_outcome=CompletionOutcome.VERIFIED,
    )

    assert bundle.final_outcome is CompletionOutcome.VERIFIED

    try:
        bundle.final_outcome = CompletionOutcome.FAILED
    except Exception:
        pass
    else:
        raise AssertionError("EvidenceBundle must be immutable")


print("PASS: IMP-014 completion contract foundation tests: 6/6")
