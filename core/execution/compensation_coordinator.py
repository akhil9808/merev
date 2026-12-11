from __future__ import annotations

import json
import uuid
from typing import Any, Callable, Mapping, Optional

from core.completion.contracts import CompletionContract
from core.execution.action_contract import ActionIdentity
from core.execution.action_journal import ActionJournal
from core.execution.compensation_contract import CompensationContract
from core.execution.post_compensation_verifier import (
    MISMATCH,
    UNABLE_TO_VERIFY,
    VERIFIED,
    PostCompensationVerifier,
)
from core.kernel.execution.execution_runtime import ExecutionContext


CompensationConfirmationHandler = Callable[
    [CompensationContract, ActionIdentity],
    bool,
]


class CompensationCoordinator:
    """
    MARK-021-B6 compensation enforcement/orchestration layer.

    This class does not execute tools directly and does not own any
    authorization, confirmation-policy, checkpoint, or rollback authority.
    Actual compensation execution is delegated to the canonical ToolExecutor.
    """

    def __init__(
        self,
        tool_executor,
        action_journal: Optional[ActionJournal] = None,
        confirmation_handler: Optional[
            CompensationConfirmationHandler
        ] = None,
    ) -> None:
        if tool_executor is None:
            raise ValueError(
                "CompensationCoordinator requires a tool_executor"
            )

        self._tool_executor = tool_executor
        self._action_journal = (
            action_journal
            if action_journal is not None
            else ActionJournal()
        )
        self._confirmation_handler = confirmation_handler

    @property
    def action_journal(self) -> ActionJournal:
        return self._action_journal

    @staticmethod
    def _new_execution_id() -> str:
        return str(uuid.uuid4())

    @staticmethod
    def _compensation_step_id(
        original_action: ActionIdentity,
    ) -> str:
        base = (
            original_action.step_id
            or original_action.action_id
            or "action"
        )
        return f"{base}:compensation"

    @staticmethod
    def _serialize_inputs(
        inputs: Mapping[str, Any],
    ) -> str:
        return json.dumps(
            dict(inputs),
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        )

    @staticmethod
    def _error_result(
        message: str,
        *,
        reason: str = "",
        exception_type: Optional[str] = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "status": "error",
            "output": message,
        }

        if reason:
            result["reason"] = reason

        if exception_type:
            result["exception_type"] = exception_type

        return result

    def _journal(
        self,
        action_id: str,
        phase: str,
        data: Optional[Mapping[str, Any]] = None,
    ) -> None:
        try:
            self._action_journal.append(
                action_id=action_id,
                phase=phase,
                data=dict(data or {}),
            )
        except Exception:
            # Journal failure must never create a second execution failure
            # path. The canonical executor follows the same observational rule.
            pass

    def _validate_contract(
        self,
        contract: CompensationContract,
        original_action: ActionIdentity,
    ) -> Optional[dict[str, Any]]:
        if not isinstance(contract, CompensationContract):
            return self._error_result(
                "Invalid compensation contract.",
                reason="invalid_contract_type",
            )

        if contract.action_id != original_action.action_id:
            return self._error_result(
                "Compensation contract does not belong to the supplied action.",
                reason="action_identity_mismatch",
            )

        if not contract.reversible:
            return self._error_result(
                "Action is not reversible.",
                reason="not_reversible",
            )

        return None

    def _obtain_contract_confirmation(
        self,
        contract: CompensationContract,
        original_action: ActionIdentity,
    ) -> bool:
        if not contract.confirmation_required:
            return True

        handler = self._confirmation_handler

        if handler is None:
            return False

        try:
            return bool(handler(contract, original_action))
        except Exception:
            return False

    def _build_compensation_context(
        self,
        contract: CompensationContract,
        original_action: ActionIdentity,
    ) -> ExecutionContext:
        execution_id = self._new_execution_id()

        metadata = {
            "worker_name": original_action.agent_name,
            "agent_name": original_action.agent_name,
            "tool_name": contract.compensation_tool_name,
            "compensation": True,
            "compensation_for_action_id": original_action.action_id,
            "original_action_id": original_action.action_id,
            "original_execution_id": original_action.execution_id,
            "original_plan_id": original_action.plan_id,
            "original_step_id": original_action.step_id,
        }

        return ExecutionContext(
            execution_id=execution_id,
            plan_id=(
                original_action.plan_id
                or f"{original_action.action_id}:plan"
            ),
            step_id=self._compensation_step_id(
                original_action
            ),
            capability_type=(
                contract.compensation_capability_type or ""
            ),
            inputs=dict(contract.compensation_inputs),
            timeout_seconds=None,
            retry_limit=0,
            metadata=metadata,
        )

    def compensate(
        self,
        contract: CompensationContract,
        original_action: ActionIdentity,
        *,
        execution_runtime=None,
        resource_policy=None,
    ) -> dict[str, Any]:
        """
        Enforce and execute a declared compensation.

        Returns a structured result rather than raising for expected
        compensation failures.
        """

        validation_error = self._validate_contract(
            contract,
            original_action,
        )

        if validation_error is not None:
            return validation_error

        if contract.mode == "manual":
            return {
                "status": "manual_required",
                "action_id": original_action.action_id,
                "description": contract.description,
                "reason": contract.reason,
            }

        if contract.mode != "automatic":
            return self._error_result(
                f"Unsupported compensation mode: {contract.mode}",
                reason="unsupported_compensation_mode",
            )

        if not contract.can_auto_compensate:
            return self._error_result(
                "Automatic compensation contract is incomplete.",
                reason="automatic_compensation_contract_invalid",
            )

        if not self._obtain_contract_confirmation(
            contract,
            original_action,
        ):
            return self._error_result(
                "Compensation confirmation was not granted.",
                reason="compensation_confirmation_not_granted",
            )

        compensation_context = self._build_compensation_context(
            contract,
            original_action,
        )

        compensation_identity = (
            ActionIdentity.from_execution_context(
                compensation_context
            )
        )

        self._journal(
            original_action.action_id,
            "compensation_started",
            {
                "compensation_action_id": (
                    compensation_identity.action_id
                ),
                "compensation_execution_id": (
                    compensation_identity.execution_id
                ),
                "compensation_tool_name": (
                    contract.compensation_tool_name
                ),
                "compensation_capability_type": (
                    contract.compensation_capability_type
                ),
                "mode": contract.mode,
                "confirmation_required": (
                    contract.confirmation_required
                ),
            },
        )

        input_data = self._serialize_inputs(
            contract.compensation_inputs
        )

        try:
            result = self._tool_executor.execute(
                contract.compensation_tool_name,
                input_data,
                description=(
                    contract.description
                    or f"Compensate action {original_action.action_id}"
                ),
                execution_runtime=execution_runtime,
                execution_context=compensation_context,
                resource_policy=resource_policy,
            )
        except Exception as exc:
            self._journal(
                original_action.action_id,
                "compensation_failed",
                {
                    "compensation_action_id": (
                        compensation_identity.action_id
                    ),
                    "reason": "tool_executor_exception",
                    "exception_type": type(exc).__name__,
                },
            )

            return self._error_result(
                "Compensation execution raised an exception.",
                reason="tool_executor_exception",
                exception_type=type(exc).__name__,
            )

        status = (
            result.get("status")
            if isinstance(result, dict)
            else None
        )

        if status == "error":
            self._journal(
                original_action.action_id,
                "compensation_failed",
                {
                    "compensation_action_id": (
                        compensation_identity.action_id
                    ),
                    "reason": "compensation_execution_failed",
                },
            )

            return {
                "status": "error",
                "output": (
                    result.get("output")
                    if isinstance(result, dict)
                    else "Compensation execution failed."
                ),
                "reason": "compensation_execution_failed",
                "compensation_action_id": (
                    compensation_identity.action_id
                ),
            }

        self._journal(
            original_action.action_id,
            "compensation_succeeded",
            {
                "compensation_action_id": (
                    compensation_identity.action_id
                ),
                "compensation_execution_id": (
                    compensation_identity.execution_id
                ),
            },
        )

        if isinstance(result, dict):
            final_result = dict(result)
        else:
            final_result = {
                "status": "success",
                "output": result,
            }

        final_result["compensation_action_id"] = (
            compensation_identity.action_id
        )

        return final_result

    def compensate_and_verify(
        self,
        contract: CompensationContract,
        original_action: ActionIdentity,
        *,
        execution_runtime=None,
        resource_policy=None,
        verification_contract: CompletionContract | None = None,
        verifier: PostCompensationVerifier | None = None,
    ) -> dict[str, Any]:
        """
        B7 governed compensation path.

        Requires an independent verification contract, executes
        compensation through B6, then performs read-only state
        verification through the canonical completion verifier.
        """

        if verification_contract is None:
            return {
                "status": "error",
                "output": (
                    "A post-compensation verification contract "
                    "is required."
                ),
                "reason": "verification_contract_required",
                "verification_status": UNABLE_TO_VERIFY,
            }

        if not isinstance(
            verification_contract,
            CompletionContract,
        ):
            return {
                "status": "error",
                "output": (
                    "Invalid post-compensation verification "
                    "contract."
                ),
                "reason": "invalid_verification_contract",
                "verification_status": UNABLE_TO_VERIFY,
            }

        compensation_result = self.compensate(
            contract,
            original_action,
            execution_runtime=execution_runtime,
            resource_policy=resource_policy,
        )

        compensation_status = (
            compensation_result.get("status")
            if isinstance(compensation_result, dict)
            else None
        )

        if compensation_status != "success":
            self._journal(
                original_action.action_id,
                "verification_failed",
                {
                    "verification_status": UNABLE_TO_VERIFY,
                    "reason": (
                        "compensation_execution_not_successful"
                    ),
                },
            )

            result = dict(
                compensation_result
                if isinstance(
                    compensation_result,
                    dict,
                )
                else {
                    "status": "error",
                    "output": str(compensation_result),
                }
            )

            result["verification_status"] = UNABLE_TO_VERIFY
            result["verification_reason"] = (
                "Compensation execution did not succeed."
            )

            return result

        verification_engine = (
            verifier
            if verifier is not None
            else PostCompensationVerifier()
        )

        try:
            verification = verification_engine.verify(
                verification_contract
            )
        except Exception as exc:
            self._journal(
                original_action.action_id,
                "verification_failed",
                {
                    "verification_status": UNABLE_TO_VERIFY,
                    "reason": "verification_exception",
                    "exception_type": type(exc).__name__,
                },
            )

            return {
                **compensation_result,
                "status": "error",
                "reason": (
                    "compensation_verification_unavailable"
                ),
                "verification_status": UNABLE_TO_VERIFY,
                "verification_reason": (
                    "Post-compensation verification raised "
                    "an exception."
                ),
                "exception_type": type(exc).__name__,
            }

        verification_payload = verification.as_dict()

        if verification.outcome == VERIFIED:
            self._journal(
                original_action.action_id,
                "verification_succeeded",
                {
                    "verification_status": VERIFIED,
                    "verification_method": verification.method,
                    "evidence_ids": list(
                        verification.evidence_ids
                    ),
                },
            )

            return {
                **compensation_result,
                "verification_status": VERIFIED,
                "verification": verification_payload,
            }

        self._journal(
            original_action.action_id,
            "verification_failed",
            {
                "verification_status": verification.outcome,
                "verification_method": verification.method,
                "evidence_ids": list(
                    verification.evidence_ids
                ),
            },
        )

        if verification.outcome == MISMATCH:
            return {
                **compensation_result,
                "status": "error",
                "reason": (
                    "compensation_verification_mismatch"
                ),
                "verification_status": MISMATCH,
                "verification": verification_payload,
            }

        return {
            **compensation_result,
            "status": "error",
            "reason": (
                "compensation_verification_unavailable"
            ),
            "verification_status": UNABLE_TO_VERIFY,
            "verification": verification_payload,
        }
