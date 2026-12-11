from __future__ import annotations

import threading
import time
from uuid import uuid4

from core.events.learning_subscriber import LearningEventSubscriber
from core.events.reflection_event_adapter import ReflectionEventAdapter
from core.events.schemas import EventType
from core.execution.execution_trace import ExecutionTrace
from core.kernel.events.event_bus import EventBus
from core.reflection.reflection_engine import ReflectionEngine


class FakeLearningEngine:
    def __init__(self):
        self.reflections = []
        self.called = threading.Event()

    def update_capability_ratings(self, reflection):
        self.reflections.append(reflection)
        self.called.set()
        return True


def build_trace():
    return ExecutionTrace(
        trace_id="imp009-test-trace",
        success=True,
        goal_satisfied=True,
        confidence_verified=True,
        confidence=0.9,
        usefulness=0.9,
        observations=("synthetic successful execution",),
        error_code=None,
    )


def test_reflection_record_reaches_learning_through_canonical_event_bus():
    event_bus = EventBus()
    learning_engine = FakeLearningEngine()

    subscriber = LearningEventSubscriber(
        learning_engine
    )

    assert event_bus.subscribe(
        "reflection.complete",
        subscriber,
    )

    reflection = ReflectionEngine().evaluate_trace(
        build_trace()
    )

    task_id = uuid4()
    session_id = uuid4()

    event = ReflectionEventAdapter.to_event(
        reflection,
        task_id=task_id,
        session_id=session_id,
    )

    assert event.event_type is EventType.REFLECTION_COMPLETED
    assert event.task_id == task_id
    assert event.session_id == session_id
    assert event.correlation_id == task_id
    assert event.payload["reflection"] is reflection

    assert event_bus.publish(event) is True

    assert learning_engine.called.wait(2.0)
    assert learning_engine.reflections == [
        reflection
    ]
