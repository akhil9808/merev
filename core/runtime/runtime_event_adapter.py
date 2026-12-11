"""
Canonical runtime event translation boundary.

NAOA-102R95.4B

RuntimeKernel continues to own its existing runtime lifecycle
events. This adapter additionally translates only those runtime
events for which IMP-013 already defines an appropriate canonical
EventType.

The existing runtime task identifier remains in the payload and
metadata. A stable UUID is derived for the canonical Event.task_id
because IMP-013 requires UUID identifiers.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Mapping
from uuid import UUID

from core.events.schemas import Event, EventType


class RuntimeEventAdapter:
    """
    Translate selected RuntimeKernel events into canonical Events.
    """

    _TASK_NAMESPACE = UUID(
        "9d4c8f52-3b7d-4b8e-9d9e-6c1d3c8a4f11"
    )

    _EVENT_TYPE_MAP = {
        "runtime_started": EventType.TASK_STARTED,
        "runtime_completed": EventType.TASK_COMPLETED,
        "runtime_failed": EventType.TASK_FAILED,
        "runtime_warning": EventType.SYSTEM_WARNING,
    }

    @classmethod
    def canonical_task_id(
        cls,
        runtime_id: str,
    ) -> UUID:
        """
        Derive a stable canonical task UUID from the existing
        runtime identifier.

        The runtime identifier itself is intentionally preserved.
        """

        if not isinstance(
            runtime_id,
            str,
        ) or not runtime_id.strip():
            raise ValueError(
                "runtime_id must be a non-empty string."
            )

        return uuid.uuid5(
            cls._TASK_NAMESPACE,
            runtime_id,
        )

    @classmethod
    def event_type_for(
        cls,
        event_name: str,
    ) -> EventType | None:
        """
        Return the canonical EventType for a runtime event.

        None means no canonical mapping currently exists.
        """

        return cls._EVENT_TYPE_MAP.get(
            event_name
        )

    @classmethod
    def to_event(
        cls,
        *,
        event_name: str,
        runtime: Any,
        session_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        payload: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        timestamp: float | None = None,
    ) -> Event | None:
        """
        Translate one supported runtime lifecycle event.

        Unsupported runtime lifecycle events return None.
        """

        event_type = cls.event_type_for(
            event_name
        )

        if event_type is None:
            return None

        runtime_id = runtime.task_id

        task_id = cls.canonical_task_id(
            runtime_id
        )

        if session_id is None:
            session_id = cls.canonical_task_id(
                f"session:{runtime_id}"
            )

        if correlation_id is None:
            correlation_id = task_id

        event_id = uuid.uuid4()

        if causation_id is None:
            causation_id = event_id

        event_payload = dict(
            payload
            if payload is not None
            else runtime.to_dict()
        )

        event_payload.setdefault(
            "runtime_id",
            runtime_id,
        )

        event_metadata = {
            "source": "RuntimeKernel",
            "runtime_id": runtime_id,
            "runtime_event": event_name,
        }

        runtime_status = getattr(
            runtime,
            "status",
            None,
        )

        if runtime_status is not None:
            event_metadata[
                "runtime_status"
            ] = runtime_status

        if metadata:
            event_metadata.update(
                metadata
            )

        return Event(
            event_id=event_id,
            event_type=event_type,
            timestamp=(
                time.time()
                if timestamp is None
                else timestamp
            ),
            task_id=task_id,
            session_id=session_id,
            producer="core.runtime.runtime_kernel.RuntimeKernel",
            payload=event_payload,
            metadata=event_metadata,
            correlation_id=correlation_id,
            causation_id=causation_id,
        )