"""
Canonical ReflectionRecord -> REFLECTION_COMPLETED event adapter.

ReflectionEngine remains transport-independent. This adapter owns
conversion of a completed canonical reflection into an EventBus event.
"""

from __future__ import annotations

from time import time
from uuid import UUID, uuid4

from core.events.schemas import Event, EventType


class ReflectionEventAdapter:
    """Convert canonical ReflectionRecord outputs into canonical events."""

    @staticmethod
    def to_event(
        reflection,
        *,
        task_id: UUID,
        session_id: UUID,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        timestamp: float | None = None,
        metadata: dict | None = None,
    ) -> Event:
        if reflection is None:
            raise ValueError("reflection is required.")

        if not isinstance(task_id, UUID):
            raise TypeError("task_id must be UUID.")

        if not isinstance(session_id, UUID):
            raise TypeError("session_id must be UUID.")

        event_id = uuid4()

        if causation_id is None:
            causation_id = event_id

        return Event(
            event_id=event_id,
            event_type=EventType.REFLECTION_COMPLETED,
            timestamp=time() if timestamp is None else timestamp,
            task_id=task_id,
            session_id=session_id,
            producer="core.reflection.reflection_engine.ReflectionEngine",
            payload={
                "reflection": reflection,
            },
            metadata={
                "source": "ReflectionEngine",
                "trace_id": str(
                    getattr(reflection, "trace_id", "")
                ),
                **(metadata or {}),
            },
            correlation_id=(
                task_id
                if correlation_id is None
                else correlation_id
            ),
            causation_id=causation_id,
        )
