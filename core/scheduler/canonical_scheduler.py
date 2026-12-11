"""
Canonical scheduler service.

NAOA-NEXT-18E

This layer owns scheduling semantics, not task execution.

Responsibilities:
- create schedules
- inspect schedules
- cancel schedules
- claim due schedules
- record execution outcome

Execution is delegated to the canonical KernelInterface by a
future lifecycle owner.

This service does not:
- start threads
- sleep
- construct RuntimeKernel
- construct RuntimeScheduler
- construct TaskEngine
- construct AgentLoop
"""

from __future__ import annotations

from typing import Any
from datetime import datetime, timezone
from time import time
from api.contracts import CanonicalAPIRequest

from core.checkpoint_manager import CheckpointManager
from core.scheduler.canonical_scheduler_store import (
    CanonicalSchedulerStore,
)


class CanonicalScheduler:
    """
    Thin semantic layer over CanonicalSchedulerStore.
    """

    def __init__(
        self,
        store: CanonicalSchedulerStore,
        *,
        checkpoint_manager: CheckpointManager | None = None,
        execution_gateway: Any | None = None,
    ) -> None:

        if not isinstance(
            store,
            CanonicalSchedulerStore,
        ):
            raise TypeError(
                "store must be CanonicalSchedulerStore."
            )

        self._store = store
        self._checkpoints = checkpoint_manager

        if execution_gateway is not None and not callable(
            execution_gateway
        ):
            raise TypeError(
                "execution_gateway must be callable."
            )

        self._execution_gateway = execution_gateway

    def create_schedule(
        self,
        *,
        session_id: str,
        query_string: str,
        due_at: float,
        schedule_id: str | None = None,
    ) -> dict[str, Any]:

        return self._store.create(
            session_id=session_id,
            query_string=query_string,
            due_at=due_at,
            schedule_id=schedule_id,
        )

    def get_schedule(
        self,
        schedule_id: str,
    ) -> dict[str, Any] | None:

        return self._store.get(
            schedule_id
        )

    def list_due(
        self,
        *,
        now: float | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:

        return self._store.list_due(
            now=now,
            limit=limit,
        )

    def claim_due(
        self,
        *,
        now: float | None = None,
    ) -> dict[str, Any] | None:

        return self._store.claim_due(
            now=now
        )

    def complete_schedule(
        self,
        schedule_id: str,
        *,
        execution_task_id: str,
    ) -> bool:

        return self._store.mark_complete(
            schedule_id,
            execution_task_id=execution_task_id,
        )

    def fail_schedule(
        self,
        schedule_id: str,
        *,
        error: str = "",
    ) -> bool:

        return self._store.mark_failed(
            schedule_id,
            error=error,
        )

    def cancel_schedule(
        self,
        schedule_id: str,
    ) -> bool:

        return self._store.cancel(
            schedule_id
        )


    def execute_due(
        self,
        *,
        now: float | None = None,
    ) -> dict[str, Any] | None:
        '''
        Claim and execute one due schedule through the
        canonical scheduled execution gateway.

        Returns None when no schedule is due.
        '''

        if self._checkpoints is None:
            raise RuntimeError(
                "CheckpointManager is required for execute_due()."
            )

        if self._execution_gateway is None:
            raise RuntimeError(
                "Execution gateway is required for execute_due()."
            )

        execution_now = (
            time()
            if now is None
            else float(now)
        )

        schedule = self._store.claim_due(
            now=execution_now
        )

        if schedule is None:
            return None

        schedule_id = schedule['schedule_id']
        session_id = schedule['session_id']
        query_string = schedule['query_string']

        try:
            execution_task_id = (
                self._checkpoints.create_task(
                    query_string
                )
            )

            bound = self._store.bind_execution_task(
                schedule_id,
                execution_task_id,
                now=execution_now,
            )

            if not bound:
                raise RuntimeError(
                    'Unable to bind execution task identity.'
                )

            request = CanonicalAPIRequest(
                query_string=query_string,
                session_id=session_id,
                client_metadata={
                    'source': 'scheduler',
                    'schedule_id': schedule_id,
                },
                request_timestamp=datetime.now(
                    timezone.utc
                ),
            )

            response = self._execution_gateway(
                request,
                execution_task_id,
            )

            if response.status.value == 'Completed':
                completed = self._store.mark_complete(
                    schedule_id,
                    execution_task_id=execution_task_id,
                )

                if not completed:
                    raise RuntimeError(
                        'Execution succeeded but schedule could not be marked completed.'
                    )

                return {
                    'schedule_id': schedule_id,
                    'session_id': session_id,
                    'execution_task_id': execution_task_id,
                    'status': 'completed',
                    'result': response.result_payload,
                }

            error = str(response.result_payload)

            self._store.mark_failed(
                schedule_id,
                error=error,
            )

            return {
                'schedule_id': schedule_id,
                'session_id': session_id,
                'execution_task_id': execution_task_id,
                'status': 'failed',
                'error': error,
            }

        except Exception as exc:
            self._store.mark_failed(
                schedule_id,
                error=str(exc),
            )
            raise


    def summary(self) -> dict[str, int]:

        return self._store.summary()

