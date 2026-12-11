from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest

from core.events.schemas import Event, EventType


EXPECTED_EVENT_TYPES = {
    "TASK_STARTED",
    "TASK_COMPLETED",
    "TASK_FAILED",
    "PLAN_CREATED",
    "STEP_STARTED",
    "STEP_COMPLETED",
    "STEP_FAILED",
    "PROVIDER_SELECTED",
    "PROVIDER_FAILED",
    "TOOL_STARTED",
    "TOOL_COMPLETED",
    "MEMORY_UPDATED",
    "REFLECTION_COMPLETED",
    "LEARNING_COMPLETED",
    "CHECKPOINT_CREATED",
    "CHECKPOINT_RESTORED",
    "SYSTEM_WARNING",
    "SYSTEM_ERROR",
}


def _build_event() -> Event:
    return Event(
        event_id=uuid4(),
        event_type=EventType.TASK_STARTED,
        timestamp=1.0,
        task_id=uuid4(),
        session_id=uuid4(),
        producer="tests.test_imp013_event_schema",
        payload={"key": "value"},
        metadata={"source": "unit-test"},
        correlation_id=uuid4(),
        causation_id=uuid4(),
    )


def test_event_type_contract_is_exact():
    assert {event_type.value for event_type in EventType} == (
        EXPECTED_EVENT_TYPES
    )


def test_event_contains_exact_required_fields():
    event = _build_event()

    assert set(event.__dataclass_fields__) == {
        "event_id",
        "event_type",
        "timestamp",
        "task_id",
        "session_id",
        "producer",
        "payload",
        "metadata",
        "correlation_id",
        "causation_id",
    }


def test_event_requires_causation_id():
    with pytest.raises(TypeError):
        Event(
            event_id=uuid4(),
            event_type=EventType.TASK_STARTED,
            timestamp=1.0,
            task_id=uuid4(),
            session_id=uuid4(),
            producer="tests.test_imp013_event_schema",
            payload={},
            metadata={},
            correlation_id=uuid4(),
        )


def test_event_is_immutable():
    event = _build_event()

    with pytest.raises(FrozenInstanceError):
        event.timestamp = 2.0
