from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from automation.evolution_governance import (
    EvolutionGovernance,
)

from core.self_improvement.generalization_validator import (
    GeneralizationValidator,
)

from core.self_improvement.private_acceptance_evaluator import (
    PrivateAcceptanceEvaluator,
)



@dataclass(frozen=True)
class PromotionRequest:
    """
    Immutable request to promote a validated candidate.

    Creating this object never mutates production.
    """

    candidate_id: str
    proposal_id: str
    target_file: str
    reason: str
    candidate: dict
    approval_receipt: Any = None


class SelfModificationPromotionGate:
    """
    Governance boundary between candidate validation and
    production mutation.

    This class does not perform source mutation itself.
    A separate mutation authority must be injected.
    """

    def __init__(
        self,
        mutation_authority: Any,
        private_acceptance_evaluator: Any = None,
        verification_executor: Any = None,
        evolution_governance: EvolutionGovernance | None = None,
    ) -> None:

        if not hasattr(
            mutation_authority,
            "promote_candidate",
        ):
            raise TypeError(
                "mutation_authority must expose "
                "promote_candidate()."
            )

        if not hasattr(
            mutation_authority,
            "rollback_candidate",
        ):
            raise TypeError(
                "mutation_authority must expose "
                "rollback_candidate()."
            )

        self._authority = (
            mutation_authority
        )

        if (
            private_acceptance_evaluator is not None
            and not isinstance(
                private_acceptance_evaluator,
                PrivateAcceptanceEvaluator,
            )
        ):
            raise TypeError(
                "private_acceptance_evaluator must "
                "implement PrivateAcceptanceEvaluator."
            )

        self._private_acceptance_evaluator = (
            private_acceptance_evaluator
        )

        if verification_executor is None:
            raise TypeError(
                "verification_executor is required."
            )

        if not hasattr(
            verification_executor,
            "is_verified",
        ):
            raise TypeError(
                "verification_executor must expose "
                "is_verified()."
            )

        self._verification_executor = (
            verification_executor
        )

        if evolution_governance is not None and not isinstance(
            evolution_governance,
            EvolutionGovernance,
        ):
            raise TypeError(
                "evolution_governance must implement EvolutionGovernance."
            )

        self._evolution_governance = evolution_governance

    def request(
        self,
        candidate: dict,
        reason: str = "",
    ) -> PromotionRequest:

        if not isinstance(
            candidate,
            dict,
        ):
            raise TypeError(
                "candidate must be a dict"
            )

        if candidate.get(
            "status"
        ) != "candidate_validated":
            raise ValueError(
                "only candidate_validated artifacts "
                "may request promotion"
            )

        candidate_id = str(
            candidate.get(
                "candidate_id",
                "",
            )
        ).strip()

        if not candidate_id:
            raise ValueError(
                "candidate_id is required"
            )

        proposal_id = str(
            candidate.get(
                "proposal_id",
                "",
            )
        ).strip()

        if not proposal_id:
            raise ValueError(
                "proposal_id is required"
            )

        target_file = str(
            candidate.get(
                "target_file",
                "",
            )
        ).strip()

        if not target_file:
            raise ValueError(
                "target_file is required"
            )

        return PromotionRequest(
            candidate_id=candidate_id,
            proposal_id=proposal_id,
            target_file=target_file,
            reason=str(
                reason
            ).strip(),
            candidate=dict(
                candidate
            ),
        )

    def promote(
        self,
        request: PromotionRequest,
        authorization: str,
    ) -> dict:

        if not isinstance(
            request,
            PromotionRequest,
        ):
            raise TypeError(
                "request must be PromotionRequest"
            )

        if str(
            authorization
        ).strip().lower() != "approve":
            return {
                "candidate_id":
                    request.candidate_id,
                "status":
                    "promotion_denied",
                "promoted":
                    False,
                "rollback_available":
                    False,
            }

        receipt = request.approval_receipt or request.candidate.get("approval_receipt")
        if receipt is None:
            return {
                "candidate_id": request.candidate_id,
                "status": "promotion_denied",
                "reason": "missing_bound_approval_receipt",
                "promoted": False,
                "rollback_available": False,
            }

        # Verify receipt binding to candidate_id, target_file, and content_hash
        r_cand = getattr(receipt, "candidate_id", None) if not isinstance(receipt, dict) else receipt.get("candidate_id")
        r_target = getattr(receipt, "target_file", None) if not isinstance(receipt, dict) else receipt.get("target_file")
        r_hash = getattr(receipt, "content_hash", None) if not isinstance(receipt, dict) else receipt.get("content_hash")
        code_payload = (
            request.candidate.get("proposed_code")
            or request.candidate.get("code")
            or request.candidate.get("content")
            or ""
        )
        import hashlib as _hashlib

        expected_hash = (
            _hashlib.sha256(str(code_payload).encode("utf-8")).hexdigest()
            if code_payload
            else request.candidate.get("content_hash")
        )
        if (
            r_cand != request.candidate_id
            or (r_target and r_target != request.target_file)
            or (expected_hash and r_hash != expected_hash)
        ):
            return {
                "candidate_id": request.candidate_id,
                "status": "promotion_denied",
                "reason": "approval_receipt_binding_mismatch",
                "promoted": False,
                "rollback_available": False,
            }

        candidate = dict(
            request.candidate
        )

        if candidate.get(
            "autonomous_upgrade",
            False,
        ):

            verification_id = (
                candidate.get(
                    "completion_verification",
                    {},
                ).get(
                    "verification_id"
                )
                if isinstance(
                    candidate.get(
                        "completion_verification"
                    ),
                    dict,
                )
                else None
            )

            if not verification_id:
                return {
                    "candidate_id":
                        request.candidate_id,
                    "status":
                        "promotion_denied",
                    "promoted":
                        False,
                    "rollback_available":
                        False,
                    "reason":
                        (
                            "Trusted objective-bound "
                            "completion verification "
                            "is required for autonomous "
                            "promotion."
                        ),
                }

            if not self._verification_executor.is_verified(
                request.candidate_id,
                verification_id,
            ):
                return {
                    "candidate_id":
                        request.candidate_id,
                    "status":
                        "promotion_denied",
                    "promoted":
                        False,
                    "rollback_available":
                        False,
                    "reason":
                        (
                            "Completion verification was "
                            "not established by the trusted "
                            "verification executor."
                        ),
                }

            generalization = candidate.get(
                "generalization"
            )

            if not isinstance(
                generalization,
                dict,
            ):
                return {
                    "candidate_id":
                        request.candidate_id,
                    "status":
                        "promotion_denied",
                    "promoted":
                        False,
                    "rollback_available":
                        False,
                    "reason":
                        (
                            "Generalization evidence is "
                            "required for autonomous upgrade."
                        ),
                }

            results = generalization.get(
                "results"
            )

            if not isinstance(
                results,
                list,
            ):
                return {
                    "candidate_id":
                        request.candidate_id,
                    "status":
                        "promotion_denied",
                    "promoted":
                        False,
                    "rollback_available":
                        False,
                    "reason":
                        (
                            "Generalization results are "
                            "required for autonomous upgrade."
                        ),
                }

            decision = (
                GeneralizationValidator.evaluate(
                    results
                )
            )

            if not decision.allowed:

                return {
                    "candidate_id":
                        request.candidate_id,
                    "status":
                        "promotion_denied",
                    "promoted":
                        False,
                    "rollback_available":
                        False,
                    "reason":
                        (
                            "Generalization gate denied "
                            "autonomous promotion: "
                            f"{decision.reason}"
                        ),
                    "generalization":
                        {
                            "held_out_count":
                                decision.held_out_count,
                            "pass_rate":
                                decision.pass_rate,
                            "mean_delta":
                                decision.mean_delta,
                            "worst_delta":
                                decision.worst_delta,
                            "executor_count":
                                decision.executor_count,
                        },
                }

            private_evaluator = (
                self._private_acceptance_evaluator
            )

            if private_evaluator is None:
                return {
                    "candidate_id":
                        request.candidate_id,
                    "status":
                        "promotion_denied",
                    "promoted":
                        False,
                    "rollback_available":
                        False,
                    "reason":
                        (
                            "Trusted private acceptance "
                            "evaluator is required for "
                            "autonomous promotion."
                        ),
                }

            private_result = (
                private_evaluator.evaluate(
                    request
                )
            )

            if not isinstance(
                private_result,
                dict,
            ):
                raise TypeError(
                    "private acceptance evaluator "
                    "must return a dict"
                )

            if not private_result.get(
                "allowed",
                False,
            ):
                return {
                    "candidate_id":
                        request.candidate_id,
                    "status":
                        "promotion_denied",
                    "promoted":
                        False,
                    "rollback_available":
                        False,
                    "reason":
                        (
                            "Private acceptance gate "
                            "denied autonomous promotion: "
                            + str(
                                private_result.get(
                                    "reason",
                                    "rejected",
                                )
                            )
                        ),
                    "private_acceptance":
                        dict(
                            private_result
                        ),
                }

        result = (
            self._authority.promote_candidate(
                request
            )
        )

        if not isinstance(
            result,
            dict,
        ):
            raise TypeError(
                "mutation authority must return a dict"
            )

        result = dict(
            result
        )

        result.setdefault(
            "candidate_id",
            request.candidate_id,
        )

        result.setdefault(
            "promoted",
            False,
        )

        result.setdefault(
            "rollback_available",
            False,
        )

        governance = self._evolution_governance

        if (
            result.get("promoted") is True
            and governance is not None
        ):
            verification_id = (
                candidate.get(
                    "completion_verification",
                    {},
                ).get(
                    "verification_id",
                    "",
                )
                if isinstance(
                    candidate.get(
                        "completion_verification"
                    ),
                    dict,
                )
                else ""
            )

            original_sha256 = str(
                candidate.get(
                    "original_sha256",
                    "",
                )
            ).strip()

            backup_path = str(
                result.get(
                    "backup_path",
                    "",
                )
            ).strip()

            if not original_sha256:
                try:
                    rollback_result = (
                        self._authority.rollback_candidate(
                            request
                        )
                    )
                except Exception:
                    raise RuntimeError(
                        "R45-H promotion produced a mutation result "
                        "without original_sha256; rollback was attempted "
                        "but provenance could not be safely established."
                    )

                raise RuntimeError(
                    "R45-H promotion denied: candidate is missing "
                    "original_sha256 required for durable provenance."
                )

            if not verification_id:
                try:
                    rollback_result = (
                        self._authority.rollback_candidate(
                            request
                        )
                    )
                except Exception:
                    raise RuntimeError(
                        "R45-H promotion produced a mutation result "
                        "without verification_id; rollback failed."
                    )

                raise RuntimeError(
                    "R45-H promotion denied: verification_id was not "
                    "available for durable provenance."
                )

            evidence = candidate.get(
                "completion_verification",
                {},
            )

            try:
                governance.record_r45h_mutation_provenance(
                    candidate_id=request.candidate_id,
                    verification_id=str(
                        verification_id
                    ),
                    target_file=request.target_file,
                    original_sha256=original_sha256,
                    backup_path=backup_path,
                    promotion_result=result,
                    rollback_result=None,
                    status="promoted",
                    evidence=(
                        evidence
                        if isinstance(
                            evidence,
                            Mapping,
                        )
                        else None
                    ),
                    proposal_id=request.proposal_id,
                    reason=request.reason,
                )
            except Exception as provenance_error:
                rollback_result = None

                try:
                    rollback_result = (
                        self._authority.rollback_candidate(
                            request
                        )
                    )
                except Exception as rollback_error:
                    raise RuntimeError(
                        "R45-H promotion mutated production, but durable "
                        "provenance failed and automatic rollback also "
                        "failed. Manual recovery is required."
                    ) from rollback_error

                try:
                    governance.record_r45h_mutation_provenance(
                        candidate_id=request.candidate_id,
                        verification_id=str(
                            verification_id
                        ),
                        target_file=request.target_file,
                        original_sha256=original_sha256,
                        backup_path=backup_path,
                        promotion_result=result,
                        rollback_result=(
                            rollback_result
                            if isinstance(
                                rollback_result,
                                Mapping,
                            )
                            else {
                                "result": rollback_result,
                            }
                        ),
                        status="rolled_back_after_provenance_failure",
                        evidence=(
                            evidence
                            if isinstance(
                                evidence,
                                Mapping,
                            )
                            else None
                        ),
                        proposal_id=request.proposal_id,
                        reason=(
                            "Automatic rollback after durable provenance "
                            "failure: "
                            + str(provenance_error)
                        ),
                    )
                except Exception:
                    # The source rollback has already been attempted.
                    # Preserve the original provenance failure as the
                    # surfaced failure rather than masking it.
                    raise RuntimeError(
                        "R45-H promotion was rolled back after durable "
                        "provenance failure, but the rollback provenance "
                        "record could not itself be persisted."
                    ) from provenance_error

                raise RuntimeError(
                    "R45-H promotion was rolled back because durable "
                    "provenance recording failed."
                ) from provenance_error

        return result

    def rollback(
        self,
        request: PromotionRequest,
    ) -> dict:

        if not isinstance(
            request,
            PromotionRequest,
        ):
            raise TypeError(
                "request must be PromotionRequest"
            )

        result = (
            self._authority.rollback_candidate(
                request
            )
        )

        if not isinstance(
            result,
            dict,
        ):
            raise TypeError(
                "mutation authority must return a dict"
            )

        result = dict(result)

        governance = self._evolution_governance

        if (
            governance is not None
            and result.get("rolled_back") is True
        ):
            candidate = dict(request.candidate)

            completion_verification = candidate.get(
                "completion_verification",
                {},
            )

            verification_id = (
                completion_verification.get(
                    "verification_id",
                    "",
                )
                if isinstance(
                    completion_verification,
                    dict,
                )
                else ""
            )

            original_sha256 = str(
                candidate.get(
                    "original_sha256",
                    "",
                )
            ).strip()

            if verification_id and original_sha256:
                governance.record_r45h_mutation_provenance(
                    candidate_id=request.candidate_id,
                    verification_id=str(
                        verification_id
                    ),
                    target_file=request.target_file,
                    original_sha256=original_sha256,
                    backup_path=str(
                        result.get(
                            "backup_path",
                            "",
                        )
                    ),
                    promotion_result={
                        "status": "rollback_requested",
                        "candidate_id": request.candidate_id,
                    },
                    rollback_result=result,
                    status="rolled_back",
                    evidence=(
                        completion_verification
                        if isinstance(
                            completion_verification,
                            Mapping,
                        )
                        else None
                    ),
                    proposal_id=request.proposal_id,
                    reason=request.reason,
                )

        return result
