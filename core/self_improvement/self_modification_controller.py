from __future__ import annotations

import hashlib
import os
import tempfile
from typing import Optional

from core.upgrade_engine import UpgradeEngine
from core.self_improvement.semantic_compatibility_validator import SemanticCompatibilityValidator
from core.self_improvement.self_improvement_verification_registry import SelfImprovementVerificationRegistry

from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmarkRegistry,
)


from core.self_improvement.held_out_evaluator import (
    HeldOutEvaluator,
    HeldOutScenario,
)

class SelfModificationController:
    """
    Convert an approved improvement proposal into a validated
    candidate modification artifact.

    This controller never mutates the live target file and never
    promotes a candidate to production.
    """

    def __init__(
        self,
        upgrade_engine: Optional[UpgradeEngine] = None,
        semantic_compatibility_validator: Optional[
            SemanticCompatibilityValidator
        ] = None,
        verification_registry: Optional[
            SelfImprovementVerificationRegistry
        ] = None,
    ) -> None:

        self._upgrade_engine = (
            upgrade_engine
            or UpgradeEngine()
        )

        self._semantic_compatibility_validator = (
            semantic_compatibility_validator
            or SemanticCompatibilityValidator()
        )

        self._verification_registry = (
            verification_registry
            or SelfImprovementVerificationRegistry()
        )

    def prepare_candidate(
        self,
        proposal: dict,
    ) -> dict:

        if not isinstance(
            proposal,
            dict,
        ):
            raise TypeError(
                "proposal must be a dict"
            )

        if proposal.get(
            "status"
        ) != "approved":
            raise ValueError(
                "proposal must be approved"
            )

        spec = proposal.get(
            "spec"
        )

        if not isinstance(
            spec,
            dict,
        ):
            raise ValueError(
                "proposal spec is required"
            )

        if spec.get(
            "execution_mode"
        ) != "unsupported":
            raise ValueError(
                "candidate preparation requires "
                "execution_mode='unsupported'"
            )

        target_file = str(
            proposal.get(
                "target_file",
                spec.get(
                    "target_file",
                    "",
                ),
            )
        ).strip()

        if not target_file:
            raise ValueError(
                "approved proposal must provide "
                "an explicit target_file"
            )

        target_path = os.path.abspath(
            target_file
        )

        verification_id = proposal.get(
            "verification_id"
        )

        if not isinstance(
            verification_id,
            str,
        ) or not verification_id.strip():
            raise ValueError(
                "approved proposal must provide "
                "a trusted verification_id"
            )

        contract = self._verification_registry.resolve(
            verification_id
        )

        generation_context = {
            "objective": contract.objective,
            "preconditions": tuple(contract.preconditions),
            "constraints": tuple(contract.constraints),
        }

        if not os.path.isfile(
            target_path
        ):
            raise FileNotFoundError(
                target_path
            )

        feature = {
            "feature": spec.get(
                "improvement",
                "",
            ),
            "file": target_path,
        }

        patch_code = (
            self._upgrade_engine.generate_code(
                feature,
                context=generation_context,
            )
        )

        if not patch_code.strip():
            raise ValueError(
                "UpgradeEngine generated an empty patch"
            )

        valid, reason = (
            self._upgrade_engine.validate_patch(
                patch_code,
                target_path,
            )
        )

        if not valid:
            raise ValueError(
                reason
            )

        with open(
            target_path,
            "r",
            encoding="utf-8",
        ) as handle:
            original_code = (
                handle.read()
            )

        semantic_result = (
            self._semantic_compatibility_validator.validate(
                original_code,
                patch_code,
            )
        )

        if not semantic_result.compatible:
            raise ValueError(
                "semantic compatibility validation failed: "
                + semantic_result.reason
            )

        passed, test_reason = (
            self._upgrade_engine.test_patch(
                original_code,
                patch_code,
                target_path,
            )
        )

        if not passed:
            raise ValueError(
                test_reason
            )

        original_hash = (
            hashlib.sha256(
                original_code.encode(
                    "utf-8"
                )
            ).hexdigest()
        )

        candidate_id = (
            "candidate-"
            + hashlib.sha256(
                (
                    proposal.get(
                        "proposal_id",
                        "",
                    )
                    + ":"
                    + original_hash
                    + ":"
                    + patch_code
                ).encode(
                    "utf-8"
                )
            ).hexdigest()[:16]
        )

        return {
            "candidate_id": candidate_id,
            "proposal_id": proposal.get(
                "proposal_id"
            ),
            "status": "candidate_ready",
            "target_file": target_path,
            "original_sha256": original_hash,
            "patch_code": patch_code,
            "validation": {
                "static": True,
                "compile_test": True,
            },
            "execution_mode": "unsupported",
            "promotion": {
                "allowed": False,
                "reason": (
                    "candidate preparation only"
                ),
            },
        }

    def evaluate_candidate(
        self,
        candidate: dict,
        test_command: list[str],
        workspace: str,
    ) -> dict:
        """
        Apply the candidate only inside the isolated workspace,
        then run the supplied regression command there.
        """

        if candidate.get("status") != "candidate_ready":
            raise ValueError(
                "candidate must be candidate_ready"
            )

        if candidate.get("promotion", {}).get("allowed") is not False:
            raise ValueError(
                "candidate promotion must remain disabled"
            )

        if not os.path.isdir(workspace):
            raise FileNotFoundError(workspace)

        target_file = str(
            candidate.get(
                "target_file",
                "",
            )
        ).strip()

        if not target_file:
            raise ValueError(
                "candidate target_file is required"
            )

        target_name = os.path.basename(
            target_file
        )

        sandbox_target = os.path.join(
            workspace,
            target_name
        )

        if not os.path.isfile(
            sandbox_target
        ):
            raise FileNotFoundError(
                sandbox_target
            )

        patch_code = str(
            candidate.get(
                "patch_code",
                "",
            )
        )

        if not patch_code.strip():
            raise ValueError(
                "candidate patch_code is empty"
            )

        with open(
            sandbox_target,
            "r",
            encoding="utf-8",
        ) as handle:
            original = handle.read()

        combined = (
            original.rstrip()
            + "\n\n# === NEXORA CANDIDATE PATCH ===\n"
            + patch_code.rstrip()
            + "\n"
        )

        with open(
            sandbox_target,
            "w",
            encoding="utf-8",
        ) as handle:
            handle.write(
                combined
            )

        import subprocess

        result = subprocess.run(
            test_command,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=120,
        )

        passed = result.returncode == 0

        return {
            "candidate_id": candidate.get(
                "candidate_id"
            ),
            "status": (
                "candidate_validated"
                if passed
                else "candidate_failed"
            ),
            "tests": {
                "passed": passed,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            },
            "promotion": {
                "allowed": False,
                "reason": "evaluation only",
            },
        }

    def evaluate_generalization(
        self,
        candidate: dict,
        benchmark_id: str,
    ) -> dict:
        """
        Produce independent held-out evidence using only a
        system-owned benchmark definition.

        Callers cannot supply scenarios or score parsers.
        This method only produces evidence.
        """

        if not isinstance(
            candidate,
            dict,
        ):
            raise TypeError(
                "candidate must be a dict"
            )

        if candidate.get(
            "status"
        ) != "candidate_ready":
            raise ValueError(
                "candidate must be candidate_ready"
            )

        benchmark = (
            HeldOutBenchmarkRegistry.get(
                benchmark_id
            )
        )

        from core.self_improvement.held_out_evaluator import (
            HeldOutEvaluator,
        )

        evaluator = HeldOutEvaluator(
            list(
                benchmark.scenarios
            ),
            benchmark.score_parser,
        )

        candidate_workspace = (
            self._create_generalization_snapshot(
                candidate,
                apply_patch=True,
            )
        )

        baseline_candidate = dict(
            candidate
        )

        baseline_candidate["patch_code"] = ""

        baseline_candidate["candidate_id"] = (
            "baseline-" + str(
                candidate.get(
                    "candidate_id",
                    "candidate",
                )
            )
        )

        baseline_workspace = (
            self._create_generalization_snapshot(
                baseline_candidate,
                apply_patch=False,
            )
        )

        results = evaluator.evaluate(
            baseline_workspace,
            candidate_workspace,
        )

        return {
            "status":
                "generalization_evaluated",
            "benchmark_id":
                benchmark.benchmark_id,
            "results":
                results,
        }

    def _create_generalization_snapshot(
        self,
        candidate: dict,
        apply_patch: bool,
    ) -> str:

        target_file = candidate.get(
            "target_file"
        )

        if not target_file:
            raise ValueError(
                "candidate target_file is required"
            )

        if not os.path.isfile(
            target_file
        ):
            raise FileNotFoundError(
                target_file
            )

        workspace = tempfile.mkdtemp(
            prefix="nexora_generalization_"
        )

        target_name = os.path.basename(
            target_file
        )

        snapshot_path = os.path.join(
            workspace,
            target_name,
        )

        with open(
            target_file,
            "r",
            encoding="utf-8",
        ) as source:
            content = source.read()

        if apply_patch:

            patch_code = str(
                candidate.get(
                    "patch_code",
                    "",
                )
            )

            if not patch_code.strip():
                raise ValueError(
                    "candidate patch_code is empty"
                )

            content = (
                content.rstrip()
                + "\n\n# === NEXORA CANDIDATE PATCH ===\n"
                + patch_code.rstrip()
                + "\n"
            )

        with open(
            snapshot_path,
            "w",
            encoding="utf-8",
        ) as destination:
            destination.write(
                content
            )

        return workspace

    def create_isolated_snapshot(
        self,
        candidate: dict,
    ) -> str:

        target_file = candidate.get(
            "target_file"
        )

        if not target_file:
            raise ValueError(
                "candidate target_file is required"
            )

        if not os.path.isfile(
            target_file
        ):
            raise FileNotFoundError(
                target_file
            )

        workspace = tempfile.mkdtemp(
            prefix="nexora_candidate_"
        )

        target_name = os.path.basename(
            target_file
        )

        snapshot_path = os.path.join(
            workspace,
            target_name,
        )

        with open(
            target_file,
            "r",
            encoding="utf-8",
        ) as source:
            content = source.read()

        with open(
            snapshot_path,
            "w",
            encoding="utf-8",
        ) as destination:
            destination.write(
                content
            )

        return workspace
