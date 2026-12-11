import threading
import time

import pytest

from core.events.runtime_lifecycle import (
    EventBusRuntimeLifecycle,
)


class FakeEventBus:
    def __init__(
        self,
        result=True,
    ):
        self.result = result
        self.calls = []

    def drain(
        self,
        timeout=None,
    ):
        self.calls.append(timeout)
        return self.result


def test_lifecycle_requires_event_bus():
    with pytest.raises(
        ValueError,
        match="event_bus is required",
    ):
        EventBusRuntimeLifecycle(
            None
        )


def test_lifecycle_requires_drain_contract():
    with pytest.raises(
        TypeError,
        match="drain",
    ):
        EventBusRuntimeLifecycle(
            object()
        )


def test_shutdown_drains_event_bus():
    event_bus = FakeEventBus()

    lifecycle = EventBusRuntimeLifecycle(
        event_bus,
        drain_timeout=5.0,
    )

    result = lifecycle.shutdown()

    assert result is True
    assert event_bus.calls == [5.0]
    assert lifecycle.is_shutdown is True
    assert lifecycle.drain_result is True


def test_shutdown_allows_timeout_override():
    event_bus = FakeEventBus()

    lifecycle = EventBusRuntimeLifecycle(
        event_bus,
        drain_timeout=5.0,
    )

    result = lifecycle.shutdown(
        timeout=1.5
    )

    assert result is True
    assert event_bus.calls == [1.5]


def test_shutdown_propagates_drain_failure_result():
    event_bus = FakeEventBus(
        result=False
    )

    lifecycle = EventBusRuntimeLifecycle(
        event_bus
    )

    result = lifecycle.shutdown()

    assert result is False
    assert lifecycle.is_shutdown is True
    assert lifecycle.drain_result is False


def test_shutdown_is_idempotent():
    event_bus = FakeEventBus()

    lifecycle = EventBusRuntimeLifecycle(
        event_bus
    )

    first = lifecycle.shutdown(
        timeout=2.0
    )

    second = lifecycle.shutdown(
        timeout=9.0
    )

    assert first is True
    assert second is True

    assert event_bus.calls == [
        2.0
    ]


def test_invalid_default_timeout_rejected():
    with pytest.raises(
        ValueError,
        match="drain_timeout",
    ):
        EventBusRuntimeLifecycle(
            FakeEventBus(),
            drain_timeout=-1,
        )


def test_invalid_shutdown_timeout_rejected():
    lifecycle = EventBusRuntimeLifecycle(
        FakeEventBus()
    )

    with pytest.raises(
        ValueError,
        match="timeout",
    ):
        lifecycle.shutdown(
            timeout=-1
        )


def test_shutdown_exception_remains_visible():
    class FailingEventBus:
        def drain(
            self,
            timeout=None,
        ):
            raise RuntimeError(
                "drain failed"
            )

    lifecycle = EventBusRuntimeLifecycle(
        FailingEventBus()
    )

    with pytest.raises(
        RuntimeError,
        match="drain failed",
    ):
        lifecycle.shutdown()

    assert lifecycle.is_shutdown is False
    assert lifecycle.drain_result is None


def test_concurrent_shutdown_drains_once():
    class BlockingEventBus:
        def __init__(self):
            self.calls = 0
            self.lock = threading.Lock()

        def drain(
            self,
            timeout=None,
        ):
            with self.lock:
                self.calls += 1

            time.sleep(0.05)

            return True

    event_bus = BlockingEventBus()

    lifecycle = EventBusRuntimeLifecycle(
        event_bus
    )

    results = []

    def shutdown():
        results.append(
            lifecycle.shutdown(
                timeout=1.0
            )
        )

    threads = [
        threading.Thread(
            target=shutdown
        )
        for _ in range(5)
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    assert event_bus.calls == 1
    assert results == [
        True,
        True,
        True,
        True,
        True,
    ]


def test_lifecycle_does_not_own_legacy_runtime_bus():
    import core.events.runtime_lifecycle as module

    source = open(
        module.__file__,
        encoding="utf-8",
    ).read()

    assert (
        "core.runtime.event_bus"
        not in source
    )

    assert (
        "RuntimeEventBus"
        not in source
    )