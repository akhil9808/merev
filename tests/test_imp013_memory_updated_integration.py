from __future__ import annotations

import time
from uuid import uuid4

import pytest

from core.events.event_bus import EventBus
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


class FakeMemoryHub:
    def __init__(self):
        self.calls = []

    def store(self, text, metadata=None):
        self.calls.append(
            (
                text,
                metadata,
            )
        )


def make_event(
    event_type=EventType.MEMORY_UPDATED,
    payload=None,
    metadata=None,
):
    event_id = uuid4()

    return Event(
        event_id=event_id,
        event_type=event_type,
        timestamp=time.time(),
        task_id=uuid4(),
        session_id=uuid4(),
        producer="tests.imp013",
        payload=payload or {"text": "canonical memory update"},
        metadata=metadata or {"source": "test"},
        correlation_id=uuid4(),
        causation_id=uuid4(),
    )


def wait_for(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if predicate():
            return True

        time.sleep(0.01)

    return predicate()


def test_memory_updated_event_persists_through_injected_memory_hub(tmp_path):
    memory_hub = FakeMemoryHub()

    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "events.jsonl",
        memory_hub=memory_hub,
    )

    received = []

    assert bus.subscribe(
        "memory.updated",
        received.append,
    )

    event = make_event(
        payload={"text": "remember this"},
        metadata={"source": "reflection"},
    )

    assert bus.publish(event)

    assert wait_for(
        lambda: len(received) == 1
    )

    assert memory_hub.calls == [
        (
            "remember this",
            {"source": "reflection"},
        )
    ]

    assert received == [event]

    assert bus.drain(timeout=2.0)


def test_non_memory_event_does_not_write_memory(tmp_path):
    memory_hub = FakeMemoryHub()

    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "events.jsonl",
        memory_hub=memory_hub,
    )

    received = []

    assert bus.subscribe(
        "task.complete",
        received.append,
    )

    event = make_event(
        event_type=EventType.TASK_COMPLETED,
        payload={"text": "must not be persisted"},
    )

    assert bus.publish(event)

    assert wait_for(
        lambda: len(received) == 1
    )

    assert memory_hub.calls == []

    assert bus.drain(timeout=2.0)


def test_memory_updated_without_text_retries_then_routes_to_dlq(tmp_path):
    memory_hub = FakeMemoryHub()
    dlq = FakeDLQ()

    bus = EventBus(
        dlq=dlq,
        event_log_path=tmp_path / "events.jsonl",
        memory_hub=memory_hub,
    )

    bus.RETRY_DELAY_SECONDS = 0

    received = []

    assert bus.subscribe(
        "memory.updated",
        received.append,
    )

    event = make_event(
        payload={"value": "missing text"},
    )

    assert bus.publish(event)

    assert wait_for(
        lambda: len(dlq.entries) == 1
    )

    assert memory_hub.calls == []
    assert received == []

    assert dlq.entries[0]["event"] == event
    assert (
        dlq.entries[0]["error_code"]
        == "SUBSCRIBER_DELIVERY_FAILED"
    )

    assert isinstance(
        dlq.entries[0]["error"],
        ValueError,
    )

    assert bus.drain(timeout=2.0)


def test_memory_hub_is_not_resolved_for_unrelated_events(
    tmp_path,
    monkeypatch,
):
    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "events.jsonl",
    )

    def fail_resolve():
        raise AssertionError(
            "MemoryHub must not resolve for unrelated events."
        )

    monkeypatch.setattr(
        bus,
        "_resolve_memory_hub",
        fail_resolve,
    )

    received = []

    assert bus.subscribe(
        "system.warning",
        received.append,
    )

    event = make_event(
        event_type=EventType.SYSTEM_WARNING,
        payload={"message": "warning"},
    )

    assert bus.publish(event)

    assert wait_for(
        lambda: len(received) == 1
    )

    assert received == [event]

    assert bus.drain(timeout=2.0)