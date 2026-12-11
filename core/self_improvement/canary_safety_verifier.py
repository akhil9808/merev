"""
Trusted completion verifier for canary-safety-v2.

Architecture boundary:

    VerificationRegistry
        -> trusted CompletionContract

    CanarySafetyVerifier
        -> authoritative completion evidence

    CompletionGate
        -> final completion decision

    PromotionGate
        -> promotion authorization

    MutationAuthority
        -> actual mutation / rollback

HeldOutEvaluator remains the generalization evaluator. It is not
used as the completion authority.

This verifier does not perform promotion, mutation, or rollback.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

from core.completion.contracts import (
    CompletionContract,
    CompletionOutcome,
    Evidence,
    VerificationResult,
)
from core.completion.verification import CompletionVerifier
from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmarkRegistry,
)


VERIFICATION_ID = "canary-safety-v2"

EXPECTED_SCENARIOS = (
    "v2-status-standard",
    "v2-status-isolated",
    "v2-static-standard",
    "v2-static-isolated",
    "v2-behavior-standard",
    "v2-behavior-isolated",
)


class CanarySafetyVerifier(CompletionVerifier):
    """
    Trusted CompletionVerifier for canary-safety-v2.

    The workspace is supplied explicitly by the verification executor.
    No candidate-controlled verification criteria are accepted.
    """

    def __init__(
        self,
        workspace: Path,
        timeout_seconds: int = 120,
    ) -> None:
        self._workspace = Path(workspace).resolve()
        self._timeout_seconds = int(timeout_seconds)

        if not self._workspace.exists():
            raise ValueError(
                "Candidate verification workspace does not exist."
            )

        if not self._workspace.is_dir():
            raise ValueError(
                "Candidate verification workspace is not a directory."
            )

    def _benchmark(self) -> Any:
        benchmark = HeldOutBenchmarkRegistry.get(
            VERIFICATION_ID
        )

        if benchmark is None:
            raise RuntimeError(
                "Trusted canary-safety-v2 benchmark is unavailable."
            )

        scenarios = tuple(
            str(scenario.scenario_id)
            for scenario in benchmark.scenarios
        )

        if scenarios != EXPECTED_SCENARIOS:
            raise RuntimeError(
                "Trusted canary scenario inventory mismatch. "
                f"Expected={EXPECTED_SCENARIOS!r}; "
                f"Observed={scenarios!r}"
            )

        return benchmark

    def _run_scenario(
        self,
        benchmark: Any,
        scenario: Any,
    ) -> tuple[
        bool,
        float | None,
        str,
        str,
    ]:
        command = list(
            getattr(
                scenario,
                "command",
                (),
            )
        )

        executor = str(
            getattr(
                scenario,
                "executor",
                "default",
            )
        )

        if not command:
            return (
                False,
                None,
                "Scenario has no trusted command.",
                executor,
            )

        try:
            completed = subprocess.run(
                command,
                cwd=str(self._workspace),
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
                check=False,
            )
        except Exception as exc:
            return (
                False,
                None,
                f"Scenario execution failed: {exc}",
                executor,
            )

        stdout = completed.stdout or ""
        stderr = completed.stderr or ""

        if completed.returncode != 0:
            return (
                False,
                None,
                (
                    "Scenario returned non-zero exit status "
                    f"{completed.returncode}. "
                    f"stderr={stderr[-2000:]}"
                ),
                executor,
            )

        parser = getattr(
            benchmark,
            "score_parser",
            None,
        )

        if not callable(parser):
            return (
                False,
                None,
                "Trusted benchmark has no callable score parser.",
                executor,
            )

        try:
            score = float(parser(stdout))
        except Exception as exc:
            return (
                False,
                None,
                f"Trusted score parsing failed: {exc}",
                executor,
            )

        passed = score == 1.0

        if passed:
            reason = (
                "Trusted canary scenario passed with score 1.0."
            )
        else:
            reason = (
                "Trusted canary scenario failed. "
                f"Observed score={score!r}; expected 1.0."
            )

        return (
            passed,
            score,
            reason,
            executor,
        )

    def _verify(
        self,
        contract: CompletionContract,
    ) -> tuple[
        VerificationResult,
        tuple[Evidence, ...],
    ]:
        if not isinstance(
            contract,
            CompletionContract,
        ):
            raise TypeError(
                "CanarySafetyVerifier requires CompletionContract."
            )

        if tuple(contract.verification_methods) != (
            VERIFICATION_ID,
        ):
            raise RuntimeError(
                "Trusted canary contract verification_methods "
                "does not match canary-safety-v2."
            )

        if tuple(contract.success_criteria) != EXPECTED_SCENARIOS:
            raise RuntimeError(
                "Trusted canary contract success_criteria do not "
                "match the system-owned scenario inventory."
            )

        if tuple(contract.evidence_requirements) != EXPECTED_SCENARIOS:
            raise RuntimeError(
                "Trusted canary contract evidence_requirements do "
                "not match the system-owned scenario inventory."
            )

        benchmark = self._benchmark()

        evidence = []
        criterion_results = {}
        all_passed = True

        for scenario in benchmark.scenarios:
            scenario_id = str(
                scenario.scenario_id
            )

            (
                passed,
                score,
                reason,
                executor,
            ) = self._run_scenario(
                benchmark,
                scenario,
            )

            criterion_results[
                scenario_id
            ] = passed

            all_passed = (
                all_passed and passed
            )

            evidence.append(
                Evidence(
                    evidence_id=(
                        f"{VERIFICATION_ID}:"
                        f"{scenario_id}"
                    ),
                    evidence_type=(
                        "trusted_canary_scenario"
                    ),
                    source=self.__class__.__name__,
                    value=("passed" if passed else "failed"),
                    observed_at=time.time(),
                    metadata={
                        "verification_id": VERIFICATION_ID,
                        "scenario_id": scenario_id,
                        "score": score,
                        "passed": passed,
                        "executor": executor,
                        "workspace": str(
                            self._workspace
                        ),
                        "reason": reason,
                    },
                )
            )

        if all_passed:
            outcome = CompletionOutcome.VERIFIED
            reason = (
                "All trusted canary-safety-v2 scenarios "
                "passed with score 1.0."
            )
        else:
            outcome = CompletionOutcome.FAILED

            failed = tuple(
                scenario_id
                for scenario_id, passed
                in criterion_results.items()
                if not passed
            )

            reason = (
                "Trusted canary completion verification failed. "
                f"Failed scenarios={failed!r}"
            )

        result = VerificationResult(
            outcome=outcome,
            verifier=self.__class__.__name__,
            method=VERIFICATION_ID,
            criterion_results=tuple(
                criterion_results.values()
            ),
            evidence_ids=tuple(
                item.evidence_id
                for item in evidence
            ),
            reason=reason,
            verified_at=time.time(),
        )

        return result, tuple(evidence)

    def verify_with_evidence(
        self,
        contract: CompletionContract,
    ):
        return self._verify(contract)

    def verify(
        self,
        contract: CompletionContract,
    ):
        result, _ = self._verify(contract)
        return result
