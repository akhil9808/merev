from __future__ import annotations

import time
from uuid import uuid4

import pytest

from core.events.learning_subscriber import (
    LearningEventSubscriber,
    create_learning_subscriber,
)
from core.events.schemas import Event, EventType


class FakeLearningEngine:
    def __init__(self):
        self.reflections = []

    def update_capability_ratings(
        self,
        reflection,
    ):
        self.reflections.append(
            reflection
        )
        return True


class FailingLearningEngine:
    def __init__(self):
        self.calls = 0

    def update_capability_ratings(
        self,
        reflection,
    ):
        self.calls += 1
        raise RuntimeError(
            "learning failed"
        )


def build_event(
    event_type=EventType.REFLECTION_COMPLETED,
    payload=None,
):
    return Event(
        event_id=uuid4(),
        event_type=event_type,
        timestamp=time.time(),
        task_id=uuid4(),
        session_id=uuid4(),
        producer=(
            "tests."
            "test_imp013_learning_event_integration"
        ),
        payload=payload or {},
        metadata={},
        correlation_id=uuid4(),
        causation_id=uuid4(),
    )


def test_learning_subscriber_requires_engine():
    with pytest.raises(
        ValueError,
        match="learning_engine is required",
    ):
        LearningEventSubscriber(
            None
        )


def test_factory_injects_learning_engine():
    engine = FakeLearningEngine()

    subscriber = (
        create_learning_subscriber(
            engine
        )
    )

    assert isinstance(
        subscriber,
        LearningEventSubscriber,
    )

    assert (
        subscriber._learning_engine
        is engine
    )


def test_reflection_completed_triggers_learning():
    engine = FakeLearningEngine()

    subscriber = LearningEventSubscriber(
        engine
    )

    reflection = object()

    event = build_event(
        payload={
            "reflection": reflection,
        }
    )

    result = subscriber.handle(
        event
    )

    assert result is True

    assert engine.reflections == [
        reflection
    ]


def test_subscriber_is_callable():
    engine = FakeLearningEngine()

    subscriber = LearningEventSubscriber(
        engine
    )

    reflection = object()

    event = build_event(
        payload={
            "reflection": reflection,
        }
    )

    result = subscriber(
        event
    )

    assert result is True

    assert engine.reflections == [
        reflection
    ]


def test_unrelated_event_does_not_trigger_learning():
    engine = FakeLearningEngine()

    subscriber = LearningEventSubscriber(
        engine
    )

    event = build_event(
        event_type=EventType.TASK_COMPLETED,
        payload={
            "reflection": object(),
        },
    )

    result = subscriber.handle(
        event
    )

    assert result is None
    assert engine.reflections == []


def test_missing_reflection_fails_explicitly():
    engine = FakeLearningEngine()

    subscriber = LearningEventSubscriber(
        engine
    )

    event = build_event(
        payload={}
    )

    with pytest.raises(
        ValueError,
        match="must contain 'reflection'",
    ):
        subscriber.handle(
            event
        )

    assert engine.reflections == []


def test_invalid_event_is_rejected():
    engine = FakeLearningEngine()

    subscriber = LearningEventSubscriber(
        engine
    )

    with pytest.raises(
        TypeError,
        match="event must be an Event",
    ):
        subscriber.handle(
            object()
        )


def test_learning_failure_is_not_swallowed():
    engine = FailingLearningEngine()

    subscriber = LearningEventSubscriber(
        engine
    )

    reflection = object()

    event = build_event(
        payload={
            "reflection": reflection,
        }
    )

    with pytest.raises(
        RuntimeError,
        match="learning failed",
    ):
        subscriber.handle(
            event
        )

    assert engine.calls == 1


def test_subscriber_calls_exact_learning_api():
    class ExactApiEngine:
        def __init__(self):
            self.received = None

        def update_capability_ratings(
            self,
            reflection,
        ):
            self.received = reflection
            return "updated"

    engine = ExactApiEngine()

    subscriber = LearningEventSubscriber(
        engine
    )

    reflection = object()

    result = subscriber(
        build_event(
            payload={
                "reflection": reflection,
            }
        )
    )

    assert result == "updated"
    assert engine.received is reflection