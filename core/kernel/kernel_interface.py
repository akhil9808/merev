"""
Published kernel interface for canonical Nexora API requests.

This module defines a thin programmatic facade over the existing
Nexora orchestration runtime.

It does not construct or duplicate runtime subsystems.

Responsibilities:
- accept CanonicalAPIRequest
- invoke the injected canonical decision engine
- validate the decision routing contract
- delegate execution through an injected runtime dispatcher
- normalize the result into CanonicalAPIResponse

The interface remains transport-agnostic. HTTP, CLI, desktop,
mobile, voice, and other adapters may call this boundary without
depending directly on Nexora's internal orchestration modules.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4

from api.contracts import (
    APIStatus,
    CanonicalAPIRequest,
    CanonicalAPIResponse,
)
from core.kernel.runtime_dispatcher import TaskDispatchResult


class KernelInterface:
    """
    Stable published request-execution boundary for Nexora.

    Runtime dependencies are injected by the composition root.
    KernelInterface does not create AgentLoop, TaskEngine,
    MemoryHub, ToolRegistry, or other runtime subsystems.
    """

    def __init__(
        self,
        decision_engine: Any,
        dispatcher: Callable[
            [str, CanonicalAPIRequest, Any],
            Any,
        ],
    ) -> None:
        if decision_engine is None:
            raise ValueError(
                "decision_engine is required."
            )

        if not callable(dispatcher):
            raise TypeError(
                "dispatcher must be callable."
            )

        self._decision_engine = decision_engine
        self._dispatcher = dispatcher
        self._scheduled_dispatcher = None

    def set_scheduled_dispatcher(
        self,
        dispatcher: Callable[
            [CanonicalAPIRequest, str],
            Any,
        ],
    ) -> None:
        if not callable(dispatcher):
            raise TypeError(
                'dispatcher must be callable.'
            )

        self._scheduled_dispatcher = dispatcher

    def execute_scheduled_task(
        self,
        request: CanonicalAPIRequest,
        execution_task_id: str,
    ) -> CanonicalAPIResponse:
        '''
        Execute an already-scheduled task directly through
        the canonical scheduled dispatcher.

        This path intentionally bypasses DecisionEngine.
        '''

        if not isinstance(
            request,
            CanonicalAPIRequest,
        ):
            raise TypeError(
                'request must be CanonicalAPIRequest.'
            )

        if not isinstance(
            execution_task_id,
            str,
        ):
            raise TypeError(
                'execution_task_id must be a string.'
            )

        if not execution_task_id.strip():
            raise ValueError(
                'execution_task_id must not be empty.'
            )

        if self._scheduled_dispatcher is None:
            raise RuntimeError(
                'Scheduled dispatcher is not configured.'
            )

        response_task_id = str(
            uuid4()
        )

        try:
            traced_request = self._with_trace_context(
                request,
                task_id=execution_task_id,
            )

            result = self._scheduled_dispatcher(
                traced_request,
                execution_task_id,
            )

            if isinstance(result, TaskDispatchResult):
                status = (
                    APIStatus.VERIFIED
                    if result.completion_verified
                    else APIStatus.FAILED
                )
                result_payload = result.result
            else:
                is_failed_str = isinstance(result, str) and result.strip().startswith(
                    ("[MEREV Runtime: LLM Error]", "[LLM ERROR]", "[ERROR]", "[TaskEngine] Completion not verified:")
                )
                is_failed_dict = isinstance(result, dict) and (
                    result.get("success") is False or str(result.get("status", "")).lower() in ("failed", "error", "unavailable")
                )
                status = APIStatus.FAILED if (is_failed_str or is_failed_dict) else APIStatus.COMPLETED
                result_payload = result

            return CanonicalAPIResponse(
                task_id=response_task_id,
                status=status,
                result_payload=result_payload,
                response_timestamp=datetime.now(
                    timezone.utc
                ),
            )

        except Exception as exc:
            return CanonicalAPIResponse(
                task_id=response_task_id,
                status=APIStatus.FAILED,
                result_payload={
                    'error': str(exc),
                },
                response_timestamp=datetime.now(
                    timezone.utc
                ),
            )


    @staticmethod
    def _with_trace_context(
        request,
        *,
        task_id=None,
    ):
        """Attach the internal IMP-015 trace propagation envelope."""

        metadata = dict(request.client_metadata)

        existing = metadata.get("_trace_context")
        trace_context = (
            dict(existing)
            if isinstance(existing, dict)
            else {}
        )

        trace_context.setdefault(
            "request_id",
            str(uuid4()),
        )
        trace_context.setdefault(
            "trace_id",
            str(uuid4()),
        )
        trace_context.setdefault(
            "correlation_id",
            str(uuid4()),
        )

        if task_id is not None:
            trace_context["task_id"] = str(task_id)

        metadata["_trace_context"] = trace_context

        return CanonicalAPIRequest(
            query_string=request.query_string,
            session_id=request.session_id,
            client_metadata=metadata,
            request_timestamp=request.request_timestamp,
        )

    def execute(
        self,
        request: CanonicalAPIRequest,
    ) -> CanonicalAPIResponse:
        """
        Execute one canonical Nexora request.

        The decision engine remains the authority for routing.
        Actual execution is delegated to the injected existing
        runtime dispatcher.
        """

        if not isinstance(
            request,
            CanonicalAPIRequest,
        ):
            raise TypeError(
                "request must be CanonicalAPIRequest."
            )

        decision_payload = (
            self._decision_engine.evaluate_request(
                request.query_string,
                context={
                    "source": "api",
                    "session_id": request.session_id,
                    "metadata": request.client_metadata,
                },
            )
        )

        outcome = decision_payload.outcome
        target = decision_payload.target

        routing_resolver = getattr(
            self._decision_engine,
            "get_request_routing",
            None,
        )

        if callable(routing_resolver):
            expected_target = routing_resolver(
                intent=decision_payload.intent,
                outcome=outcome,
            )
        else:
            legacy_resolver = getattr(
                self._decision_engine,
                "get_outcome_routing",
                None,
            )

            if not callable(legacy_resolver):
                raise AttributeError(
                    "DecisionEngine must provide "
                    "get_request_routing() or "
                    "get_outcome_routing()."
                )

            expected_target = legacy_resolver(outcome)

        if target != expected_target:
            raise RuntimeError(
                "Decision payload target mismatch: "
                f"outcome={outcome!r}, "
                f"target={target!r}, "
                f"expected={expected_target!r}"
            )

        task_id = str(
            uuid4()
        )

        try:
            traced_request = self._with_trace_context(
                request,
            )

            result = self._dispatcher(
                target,
                traced_request,
                decision_payload,
            )

            if isinstance(result, TaskDispatchResult):
                status = (
                    APIStatus.VERIFIED
                    if result.completion_verified
                    else APIStatus.FAILED
                )
                result_payload = result.result
            else:
                is_failed_str = isinstance(result, str) and result.strip().startswith(
                    ("[MEREV Runtime: LLM Error]", "[LLM ERROR]", "[ERROR]", "[TaskEngine] Completion not verified:")
                )
                is_failed_dict = isinstance(result, dict) and (
                    result.get("success") is False or str(result.get("status", "")).lower() in ("failed", "error", "unavailable")
                )
                status = APIStatus.FAILED if (is_failed_str or is_failed_dict) else APIStatus.COMPLETED
                result_payload = result

            return CanonicalAPIResponse(
                task_id=task_id,
                status=status,
                result_payload=result_payload,
                response_timestamp=datetime.now(
                    timezone.utc
                ),
            )

        except Exception as exc:
            return CanonicalAPIResponse(
                task_id=task_id,
                status=APIStatus.FAILED,
                result_payload={
                    "error": str(exc),
                },
                response_timestamp=datetime.now(
                    timezone.utc
                ),
            )
