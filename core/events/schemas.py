"""
Canonical event schema for Nexora.

IMP-013 defines the transport-agnostic event contract used by the
canonical EventBus. This module contains schema definitions only.
It performs no dispatching, persistence, scheduling, or transport work.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping
from uuid import UUID


class EventType(str, Enum):
    """Supported canonical event types defined by IMP-013."""

    TASK_STARTED = "TASK_STARTED"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_FAILED = "TASK_FAILED"

    PLAN_CREATED = "PLAN_CREATED"

    STEP_STARTED = "STEP_STARTED"
    STEP_COMPLETED = "STEP_COMPLETED"
    STEP_FAILED = "STEP_FAILED"

    PROVIDER_SELECTED = "PROVIDER_SELECTED"
    PROVIDER_FAILED = "PROVIDER_FAILED"

    TOOL_STARTED = "TOOL_STARTED"
    TOOL_COMPLETED = "TOOL_COMPLETED"

    MEMORY_UPDATED = "MEMORY_UPDATED"

    REFLECTION_COMPLETED = "REFLECTION_COMPLETED"
    LEARNING_COMPLETED = "LEARNING_COMPLETED"

    CHECKPOINT_CREATED = "CHECKPOINT_CREATED"
    CHECKPOINT_RESTORED = "CHECKPOINT_RESTORED"

    SYSTEM_WARNING = "SYSTEM_WARNING"
    SYSTEM_ERROR = "SYSTEM_ERROR"


@dataclass(frozen=True)
class Event:
    """
    Immutable canonical event model.

    Every field is required by the IMP-013 event schema contract.
    Runtime validation and routing belong to EventBus, not this model.
    """

    event_id: UUID
    event_type: EventType
    timestamp: float
    task_id: UUID
    session_id: UUID
    producer: str
    payload: Mapping[str, Any]
    metadata: Mapping[str, Any]
    correlation_id: UUID
    causation_id: UUID
