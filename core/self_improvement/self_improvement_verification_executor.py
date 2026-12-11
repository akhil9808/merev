"""Trusted objective-bound verification executor.

This component bridges the system-owned self-improvement verification
registry to the generic completion-verification machinery.

The executor owns verification provenance for the lifetime of the
governed upgrade operation. Promotion must consult this executor rather
than trusting completion-verification data supplied by a candidate.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.completion.contracts import CompletionContract
from core.completion.evidence import EvidenceBundleBuilder
from core.completion.gate import CompletionGate
from core.completion.verification import FilesystemVerifier
from core.self_improvement.canary_safety_verifier import CanarySafetyVerifier


class _WorkspaceFilesystemVerifier(FilesystemVerifier):
    """Resolve relative filesystem criteria inside one candidate workspace."""

    def __init__(self, workspace: Path) -> None:
        super().__init__()
        self._workspace = workspace.resolve()

    def _resolve_criterion_path(self, path_text: str) -> str:
        candidate = (self._workspace / path_text).resolve()

        try:
            candidate.relative_to(self._workspace)
        except ValueError as exc:
            raise ValueError(
                "Verification path escapes candidate workspace."
            ) from exc

        return str(candidate)

    def verify(self, criterion: str):
        if ":" not in criterion:
            return super().verify(criterion)

        operation, value = criterion.split(":", 1)

        if operation in {
            "exists",
            "absent",
            "sha256",
        }:
            if operation == "sha256" and "=" in value:
                path_text, expected = value.split("=", 1)
                value = (
                    self._resolve_criterion_path(path_text)
                    + "="
                    + expected
                )
            else:
                value = self._resolve_criterion_path(value)

            criterion = operation + ":" + value

        return super().verify(criterion)

    def scoped_contract(
        self,
        contract: CompletionContract,
    ) -> CompletionContract:
        """Return a workspace-scoped copy of filesystem criteria."""

        scoped_criteria = []

        for criterion in contract.success_criteria:
            criterion = criterion.strip()

            if criterion.startswith(
                ("exists:", "absent:", "sha256:")
            ):
                operation, value = criterion.split(
                    ":",
                    1,
                )

                if operation == "sha256":
                    if "=" not in value:
                        scoped_criteria.append(
                            criterion
                        )
                        continue

                    path_text, expected_hash = (
                        value.split("=", 1)
                    )

                    scoped_path = (
                        self._resolve_criterion_path(
                            path_text.strip()
                        )
                    )

                    scoped_criteria.append(
                        "sha256:"
                        + scoped_path
                        + "="
                        + expected_hash.strip()
                    )
                    continue

                scoped_path = (
                    self._resolve_criterion_path(
                        value.strip()
                    )
                )

                scoped_criteria.append(
                    operation
                    + ":"
                    + scoped_path
                )
                continue

            # Non-filesystem criteria are preserved exactly.
            scoped_criteria.append(criterion)

        return CompletionContract(
            objective=contract.objective,
            preconditions=contract.preconditions,
            constraints=contract.constraints,
            success_criteria=tuple(
                scoped_criteria
            ),
            verification_methods=contract.verification_methods,
            evidence_requirements=contract.evidence_requirements,
            failure_criteria=contract.failure_criteria,
            timeout_seconds=contract.timeout_seconds,
            rollback_required=contract.rollback_required,
            escalation_required=contract.escalation_required,
        )


class SelfImprovementVerificationExecutor:
    """Execute and record trusted objective-bound completion verification."""

    def __init__(self, verification_registry: Any) -> None:
        if verification_registry is None:
            raise TypeError(
                "verification_registry is required."
            )

        if not hasattr(
            verification_registry,
            "resolve",
        ):
            raise TypeError(
                "verification_registry must expose resolve()."
            )

        self._registry = verification_registry

        # candidate_id -> trusted verification result.
        # Promotion may only succeed for entries created here.
        self._verified_candidates: dict[str, dict] = {}

    def verify_candidate(
        self,
        proposal: dict,
        workspace,
        execution_id: str,
    ) -> dict:
        if not isinstance(proposal, dict):
            raise TypeError("proposal must be a dict.")

        verification_id = proposal.get(
            "verification_id"
        )

        if not verification_id:
            return {
                "verification_id": None,
                "status": "verification_failed",
                "verified": False,
                "decision": {
                    "allowed": False,
                    "reason": (
                        "Approved proposal has no "
                        "verification_id."
                    ),
                },
            }

        contract = self._registry.resolve(
            verification_id
        )

        workspace_path = Path(workspace).resolve()

        if not workspace_path.exists():
            return {
                "verification_id": verification_id,
                "status": "verification_failed",
                "verified": False,
                "decision": {
                    "allowed": False,
                    "reason": (
                        "Candidate verification workspace "
                        "does not exist."
                    ),
                },
            }

        if verification_id == "canary-safety-v2":
            verifier = CanarySafetyVerifier(
                workspace_path
            )
            verification_contract = contract
        else:
            verifier = _WorkspaceFilesystemVerifier(
                workspace_path
            )
            verification_contract = verifier.scoped_contract(
                contract
            )

        builder = EvidenceBundleBuilder(
            verifier=verifier
        )

        bundle = builder.build(
            verification_contract,
            execution_id=str(execution_id),
            task_id=str(execution_id),
            objective=contract.objective,
        )

        decision = CompletionGate().evaluate(
            execution_succeeded=True,
            evidence_bundle=bundle,
        )

        verified = bool(
            getattr(
                decision,
                "can_complete",
                False,
            )
        )

        result = {
            "verification_id": verification_id,
            "objective": contract.objective,
            "status": (
                "verified"
                if verified
                else "verification_failed"
            ),
            "verified": verified,
            "decision": {
                "allowed": verified,
                "reason": getattr(
                    decision,
                    "reason",
                    "",
                ),
            },
            "evidence_bundle": bundle,
        }

        candidate_id = str(execution_id)

        if verified:
            self._verified_candidates[
                candidate_id
            ] = {
                "verification_id": verification_id,
                "objective": contract.objective,
                "result": result,
            }

        return result

    def is_verified(
        self,
        candidate_id: str,
        verification_id: str,
    ) -> bool:
        record = self._verified_candidates.get(
            str(candidate_id)
        )

        if not isinstance(record, dict):
            return False

        return (
            record.get("verification_id")
            == verification_id
            and isinstance(
                record.get("result"),
                dict,
            )
            and record["result"].get("verified")
            is True
        )
