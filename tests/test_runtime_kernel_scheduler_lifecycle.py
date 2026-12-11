"""
Unit tests for RuntimeKernel scheduler lifecycle.

Verifies that RuntimeKernel correctly manages the scheduler
polling thread without owning scheduling semantics.
"""

from __future__ import annotations

import time
import threading

from core.runtime.runtime_kernel import RuntimeKernel


class FakeScheduler:
    """Fake scheduler that tracks execute_due() calls."""

    def __init__(self):
        self.call_count = 0
        self.lock = threading.Lock()

    def execute_due(self):
        with self.lock:
            self.call_count += 1


class FailingScheduler:
    """Fake scheduler that raises exceptions."""

    def __init__(self):
        self.call_count = 0
        self.lock = threading.Lock()

    def execute_due(self):
        with self.lock:
            self.call_count += 1
        raise RuntimeError("Scheduler execution failed")


def test_configure_scheduler_polling_requires_callable():
    kernel = RuntimeKernel()
    kernel.boot()

    try:
        kernel.configure_scheduler_polling(
            "not-callable"
        )
    except TypeError as exc:
        assert "must be callable" in str(exc)
        return

    raise AssertionError(
        "configure_scheduler_polling must require callable."
    )


def test_configure_scheduler_polling_rejects_invalid_interval():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    # Test zero interval
    try:
        kernel.configure_scheduler_polling(
            scheduler.execute_due,
            poll_interval_seconds=0,
        )
    except ValueError as exc:
        assert "positive number" in str(exc)
    else:
        raise AssertionError(
            "configure_scheduler_polling must reject zero interval."
        )

    # Test negative interval
    try:
        kernel.configure_scheduler_polling(
            scheduler.execute_due,
            poll_interval_seconds=-1,
        )
    except ValueError as exc:
        assert "positive number" in str(exc)
    else:
        raise AssertionError(
            "configure_scheduler_polling must reject negative interval."
        )

    # Test boolean (common mistake)
    try:
        kernel.configure_scheduler_polling(
            scheduler.execute_due,
            poll_interval_seconds=True,
        )
    except ValueError as exc:
        assert "positive number" in str(exc)
    else:
        raise AssertionError(
            "configure_scheduler_polling must reject boolean interval."
        )


def test_start_requires_configuration():
    kernel = RuntimeKernel()
    kernel.boot()

    try:
        kernel.start_scheduler_lifecycle()
    except RuntimeError as exc:
        assert "not been configured" in str(exc)
        return

    raise AssertionError(
        "start_scheduler_lifecycle must require configuration."
    )


def test_start_scheduler_lifecycle_starts_thread():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    started = kernel.start_scheduler_lifecycle()

    assert started is True

    status = kernel.scheduler_lifecycle_status()

    assert status["configured"] is True
    assert status["running"] is True
    assert status["poll_interval_seconds"] == 0.1

    # Wait for at least one poll cycle
    time.sleep(0.3)

    with scheduler.lock:
        call_count = scheduler.call_count

    assert call_count >= 2, (
        f"Expected at least 2 calls, got {call_count}"
    )

    # Clean up
    kernel.stop_scheduler_lifecycle(timeout=1.0)


def test_start_is_idempotent():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    first = kernel.start_scheduler_lifecycle()
    second = kernel.start_scheduler_lifecycle()

    assert first is True
    assert second is False

    status = kernel.scheduler_lifecycle_status()
    assert status["running"] is True

    # Clean up
    kernel.stop_scheduler_lifecycle(timeout=1.0)


def test_stop_scheduler_lifecycle_terminates_cleanly():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    kernel.start_scheduler_lifecycle()

    # Verify it's running
    status = kernel.scheduler_lifecycle_status()
    assert status["running"] is True

    # Stop it
    stopped = kernel.stop_scheduler_lifecycle(timeout=1.0)

    assert stopped is True

    # Verify it stopped
    status = kernel.scheduler_lifecycle_status()
    assert status["running"] is False


def test_stop_is_idempotent():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    kernel.start_scheduler_lifecycle()

    first = kernel.stop_scheduler_lifecycle(timeout=1.0)
    second = kernel.stop_scheduler_lifecycle(timeout=1.0)

    assert first is True
    assert second is True


def test_scheduler_exceptions_do_not_kill_poller():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FailingScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    kernel.start_scheduler_lifecycle()

    # Wait for multiple poll cycles
    time.sleep(0.35)

    status = kernel.scheduler_lifecycle_status()

    # Thread should still be running
    assert status["running"] is True

    # Last error should be captured
    assert status["last_error"] is not None
    assert "Scheduler execution failed" in status["last_error"]

    # Multiple calls should have been attempted
    with scheduler.lock:
        call_count = scheduler.call_count

    assert call_count >= 2, (
        f"Expected at least 2 calls despite exceptions, got {call_count}"
    )

    # Clean up
    kernel.stop_scheduler_lifecycle(timeout=1.0)


def test_shutdown_delegates_to_stop_scheduler_lifecycle():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    kernel.start_scheduler_lifecycle()

    status = kernel.scheduler_lifecycle_status()
    assert status["running"] is True

    # Call shutdown instead of stop_scheduler_lifecycle
    stopped = kernel.shutdown(timeout=1.0)

    assert stopped is True

    status = kernel.scheduler_lifecycle_status()
    assert status["running"] is False


def test_cannot_reconfigure_while_running():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    kernel.start_scheduler_lifecycle()

    try:
        kernel.configure_scheduler_polling(
            scheduler.execute_due,
            poll_interval_seconds=0.2,
        )
    except RuntimeError as exc:
        assert "cannot be reconfigured while running" in str(exc)
    else:
        raise AssertionError(
            "Reconfiguration while running must be rejected."
        )
    finally:
        kernel.stop_scheduler_lifecycle(timeout=1.0)


def test_stop_with_invalid_timeout_raises():
    kernel = RuntimeKernel()
    kernel.boot()

    scheduler = FakeScheduler()

    kernel.configure_scheduler_polling(
        scheduler.execute_due,
        poll_interval_seconds=0.1,
    )

    kernel.start_scheduler_lifecycle()

    try:
        kernel.stop_scheduler_lifecycle(timeout=-1)
    except ValueError as exc:
        assert "non-negative" in str(exc)
    finally:
        # Clean up properly
        kernel.stop_scheduler_lifecycle(timeout=1.0)
