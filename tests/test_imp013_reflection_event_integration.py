from __future__ import annotations

import time
from uuid import uuid4

from core.events.event_bus import EventBus
from core.events.reflection_subscriber import (
    ReflectionEventSubscriber,
)
from core.events.schemas import Event, EventType


class FakeDLQ:
    def __init__(self):
        self.entries = []

    def store(
        self,
        event,
        subscriber_class=None,
        error=None,
        error_code=None,
    ):
        self.entries.append(
            {
                "event": event,
                "subscriber_class": subscriber_class,
                "error": error,
                "error_code": error_code,
            }
        )

    def retrieve_events(self):
        return list(self.entries)


class FakeReflectionEngine:
    def __init__(self):
        self.events = []

    def reflect(
        self,
        event,
    ):
        self.events.append(event)


def make_event(
    event_type,
):
    return Event(
        event_id=uuid4(),
        event_type=event_type,
        timestamp=time.time(),
        task_id=uuid4(),
        session_id=uuid4(),
        producer="tests.imp013.step2g",
        payload={
            "result": "test",
        },
        metadata={
            "source": "test",
        },
        correlation_id=uuid4(),
        causation_id=uuid4(),
    )


def wait_for(
    predicate,
    timeout=2.0,
):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if predicate():
            return True

        time.sleep(0.01)

    return predicate()


def build_integration(tmp_path):
    dlq = FakeDLQ()

    bus = EventBus(
        dlq=dlq,
        event_log_path=tmp_path / "events.jsonl",
    )

    reflection_engine = FakeReflectionEngine()

    subscriber = ReflectionEventSubscriber(
        event_bus=bus,
        reflection_engine=reflection_engine,
    )

    return (
        bus,
        dlq,
        reflection_engine,
        subscriber,
    )


def test_register_subscribes_reflection_integration(tmp_path):
    (
        bus,
        _,
        reflection_engine,
        subscriber,
    ) = build_integration(tmp_path)

    assert subscriber.register() is True

    event = make_event(
        EventType.TASK_COMPLETED
    )

    assert bus.publish(event) is True

    assert wait_for(
        lambda: reflection_engine.events == [event]
    )

    assert bus.drain(timeout=2.0)


def test_task_completed_triggers_reflection(tmp_path):
    (
        bus,
        _,
        reflection_engine,
        subscriber,
    ) = build_integration(tmp_path)

    assert subscriber.register()

    event = make_event(
        EventType.TASK_COMPLETED
    )

    assert bus.publish(event)

    assert wait_for(
        lambda: len(reflection_engine.events) == 1
    )

    assert reflection_engine.events[0] == event

    assert bus.drain(timeout=2.0)


def test_task_failed_triggers_reflection(tmp_path):
    (
        bus,
        _,
        reflection_engine,
        subscriber,
    ) = build_integration(tmp_path)

    assert subscriber.register()

    event = make_event(
        EventType.TASK_FAILED
    )

    assert bus.publish(event)

    assert wait_for(
        lambda: len(reflection_engine.events) == 1
    )

    assert reflection_engine.events[0] == event

    assert bus.drain(timeout=2.0)


def test_unrelated_event_does_not_trigger_reflection(tmp_path):
    (
        bus,
        _,
        reflection_engine,
        subscriber,
    ) = build_integration(tmp_path)

    assert subscriber.register()

    event = make_event(
        EventType.SYSTEM_WARNING
    )

    assert bus.publish(event)

    time.sleep(0.1)

    assert reflection_engine.events == []

    assert bus.drain(timeout=2.0)


def test_unregister_stops_reflection_delivery(tmp_path):
    (
        bus,
        _,
        reflection_engine,
        subscriber,
    ) = build_integration(tmp_path)

    assert subscriber.register()
    assert subscriber.unregister()

    event = make_event(
        EventType.TASK_COMPLETED
    )

    assert bus.publish(event)

    time.sleep(0.1)

    assert reflection_engine.events == []

    assert bus.drain(timeout=2.0)


def test_reflection_failure_uses_eventbus_retry_and_dlq(tmp_path):
    class FailingReflectionEngine:
        def __init__(self):
            self.calls = 0

        def reflect(
            self,
            event,
        ):
            self.calls += 1
            raise RuntimeError(
                "reflection failed"
            )

    dlq = FakeDLQ()

    bus = EventBus(
        dlq=dlq,
        event_log_path=tmp_path / "events.jsonl",
    )

    bus.RETRY_DELAY_SECONDS = 0

    engine = FailingReflectionEngine()

    subscriber = ReflectionEventSubscriber(
        event_bus=bus,
        reflection_engine=engine,
    )

    assert subscriber.register()

    event = make_event(
        EventType.TASK_FAILED
    )

    assert bus.publish(event)

    assert wait_for(
        lambda: len(dlq.entries) == 1
    )

    assert engine.calls == bus.MAX_DELIVERY_ATTEMPTS

    assert dlq.entries[0]["event"] == event

    assert (
        dlq.entries[0]["error_code"]
        == "SUBSCRIBER_DELIVERY_FAILED"
    )

    assert bus.drain(timeout=2.0)