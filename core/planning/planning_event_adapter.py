"""
Canonical planning event translation boundary.

Produces PLAN_CREATED events from the immutable canonical Plan
without coupling PlanningEngine itself to EventBus infrastructure.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Mapping
from uuid import UUID

from core.events.schemas import Event, EventType


class PlanningEventAdapter:
    """
    Translate canonical Plan creation into a canonical Event.
    """

    # Must remain aligned with RuntimeEventAdapter so the same
    # runtime/task identifier resolves to the same canonical UUID.
    _TASK_NAMESPACE = UUID(
        "9d4c8f52-3b7d-4b8e-9d9e-6c1d3c8a4f11"
    )

    @classmethod
    def canonical_task_id(
        cls,
        task_id: str | UUID,
    ) -> UUID:
        """
        Preserve UUID task IDs and deterministically translate
        existing string task IDs into the canonical UUID form.
        """

        if isinstance(task_id, UUID):
            return task_id

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError(
                "task_id must be a non-empty string or UUID."
            )

        normalized = task_id.strip()

        try:
            return UUID(normalized)
        except ValueError:
            return uuid.uuid5(
                cls._TASK_NAMESPACE,
                normalized,
            )

    @classmethod
    def canonical_session_id(
        cls,
        task_id: UUID,
        session_id: str | UUID | None,
    ) -> UUID:
        """
        Preserve supplied UUID session IDs.

        Existing non-UUID session identifiers are deterministically
        translated. Missing session IDs derive from the task ID,
        matching RuntimeEventAdapter behavior.
        """

        if isinstance(session_id, UUID):
            return session_id

        if isinstance(session_id, str) and session_id.strip():
            normalized = session_id.strip()

            try:
                return UUID(normalized)
            except ValueError:
                return uuid.uuid5(
                    cls._TASK_NAMESPACE,
                    f"session:{normalized}",
                )

        return uuid.uuid5(
            cls._TASK_NAMESPACE,
            f"session:{task_id}",
        )

    @classmethod
    def to_event(
        cls,
        *,
        plan: Any,
        task_id: str | UUID,
        session_id: str | UUID | None = None,
        correlation_id: str | UUID | None = None,
        causation_id: str | UUID | None = None,
        timestamp: float | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Event:
        """
        Translate one canonical Plan into PLAN_CREATED.
        """

        if plan is None:
            raise ValueError("plan is required.")

        canonical_task_id = cls.canonical_task_id(
            task_id
        )

        canonical_session_id = cls.canonical_session_id(
            canonical_task_id,
            session_id,
        )

        if correlation_id is None:
            canonical_correlation_id = canonical_task_id
        elif isinstance(correlation_id, UUID):
            canonical_correlation_id = correlation_id
        elif isinstance(correlation_id, str) and correlation_id.strip():
            try:
                canonical_correlation_id = UUID(
                    correlation_id.strip()
                )
            except ValueError:
                canonical_correlation_id = uuid.uuid5(
                    cls._TASK_NAMESPACE,
                    correlation_id.strip(),
                )
        else:
            raise ValueError(
                "correlation_id must be a UUID, non-empty string, or None."
            )

        event_id = uuid.uuid4()

        if causation_id is None:
            canonical_causation_id = event_id
        elif isinstance(causation_id, UUID):
            canonical_causation_id = causation_id
        elif isinstance(causation_id, str) and causation_id.strip():
            try:
                canonical_causation_id = UUID(
                    causation_id.strip()
                )
            except ValueError:
                canonical_causation_id = uuid.uuid5(
                    cls._TASK_NAMESPACE,
                    f"causation:{causation_id.strip()}",
                )
        else:
            raise ValueError(
                "causation_id must be a UUID, non-empty string, or None."
            )

        payload = {
            "plan_id": plan.plan_id,
            "goal": plan.goal,
            "steps": [
                {
                    "step_id": step.step_id,
                    "task": step.task,
                    "original_query": step.original_query,
                    "capability": step.capability,
                    "dependencies": list(step.dependencies),
                    "parallel_eligible": step.parallel_eligible,
                    "retry_limit": step.retry_limit,
                    "fallback_step_id": step.fallback_step_id,
                    "inputs": dict(step.inputs),
                    "metadata": dict(step.metadata),
                }
                for step in plan.steps
            ],
            "plan_metadata": dict(plan.metadata),
        }

        event_metadata = {
            "source": "PlanningEngine",
            "plan_id": plan.plan_id,
            "step_count": len(plan.steps),
        }

        if metadata:
            event_metadata.update(metadata)

        return Event(
            event_id=event_id,
            event_type=EventType.PLAN_CREATED,
            timestamp=(
                time.time()
                if timestamp is None
                else timestamp
            ),
            task_id=canonical_task_id,
            session_id=canonical_session_id,
            producer="core.task_engine.TaskEngine",
            payload=payload,
            metadata=event_metadata,
            correlation_id=canonical_correlation_id,
            causation_id=canonical_causation_id,
        )
