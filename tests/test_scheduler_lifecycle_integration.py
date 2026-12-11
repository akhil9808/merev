"""
Integration tests for complete scheduler lifecycle.

Verifies end-to-end scheduler execution through the
canonical service composition graph.
"""

from __future__ import annotations

import time
import threading
from pathlib import Path

from core.kernel.bootstrap.bootstrap import Bootstrap
from core.scheduler.canonical_scheduler_store import (
    CanonicalSchedulerStore,
)


def test_bootstrap_starts_scheduler_lifecycle(tmp_path):
    """
    Verify that Bootstrap.boot() starts the scheduler
    lifecycle after assembling the service graph.
    """

    bootstrap = Bootstrap()
    kernel = bootstrap.boot()

    runtime_kernel = (
        kernel.container.get(
            "runtime_kernel"
        )
    )

    status = (
        runtime_kernel.scheduler_lifecycle_status()
    )

    assert status["configured"] is True, (
        "Scheduler polling should be configured."
    )

    assert status["running"] is True, (
        "Scheduler lifecycle should be started by bootstrap."
    )

    # Clean up
    runtime_kernel.stop_scheduler_lifecycle(
        timeout=2.0
    )


def test_cognitive_kernel_shutdown_stops_scheduler():
    """
    Verify that CognitiveKernel.shutdown() stops the
    scheduler lifecycle cleanly.
    """

    bootstrap = Bootstrap()
    kernel = bootstrap.boot()

    runtime_kernel = (
        kernel.container.get(
            "runtime_kernel"
        )
    )

    status = (
        runtime_kernel.scheduler_lifecycle_status()
    )

    assert status["running"] is True

    # Shutdown via CognitiveKernel
    stopped = kernel.shutdown(timeout=2.0)

    assert stopped is True

    status = (
        runtime_kernel.scheduler_lifecycle_status()
    )

    assert status["running"] is False


def test_end_to_end_scheduler_execution(tmp_path):
    """
    Verify that a scheduled task is executed by the
    RuntimeKernel poller through the full canonical chain.

    Note: This test verifies the mechanics of scheduler
    execution but may result in a 'claimed' or 'failed'
    status depending on whether the actual task execution
    completes within the test timeout.
    """

    # Use isolated scheduler database
    db_path = str(tmp_path / "scheduler.db")

    # Bootstrap the system
    bootstrap = Bootstrap()
    kernel = bootstrap.boot()

    runtime_kernel = (
        kernel.container.get(
            "runtime_kernel"
        )
    )

    # Replace the scheduler store with one using our temp DB
    # so we don't interfere with any existing schedules
    scheduler_store = CanonicalSchedulerStore(
        db_path=db_path
    )

    scheduler = (
        kernel.container.get(
            "scheduler"
        )
    )

    # Inject our isolated store
    original_store = scheduler._store
    scheduler._store = scheduler_store

    try:
        # Create a schedule that is already due
        now = time.time()

        scheduler.create_schedule(
            schedule_id="test-schedule-001",
            session_id="test-session-001",
            query_string="echo test",
            due_at=now - 1.0,  # Already past due
        )

        # Verify it's pending
        record = scheduler.get_schedule(
            "test-schedule-001"
        )

        assert record["status"] == "pending"

        # Wait for scheduler poller to pick it up
        # Poll interval is 1.0s, give it up to 3 seconds
        max_wait = 3.0
        start = time.time()

        while time.time() - start < max_wait:
            record = scheduler.get_schedule(
                "test-schedule-001"
            )

            if record["status"] != "pending":
                break

            time.sleep(0.2)

        # Verify the schedule was processed
        final_record = scheduler.get_schedule(
            "test-schedule-001"
        )

        # Status should have changed from pending
        # (claimed, completed, or failed are all valid -
        # what matters is that the poller picked it up)
        assert final_record["status"] != "pending", (
            f"Schedule should have been picked up by poller, "
            f"but status is still pending"
        )

        # If status is claimed or later, execution_task_id
        # should be bound (may be empty string initially)
        if final_record["status"] in ("claimed", "completed", "failed"):
            assert "execution_task_id" in final_record, (
                "execution_task_id field should exist"
            )

    finally:
        # Restore original store
        scheduler._store = original_store

        # Clean up
        runtime_kernel.stop_scheduler_lifecycle(
            timeout=2.0
        )

        scheduler_store.close()


def test_no_duplicate_scheduler_poller():
    """
    Verify that within a single bootstrap instance,
    start_scheduler_lifecycle is idempotent.
    """

    bootstrap = Bootstrap()
    kernel = bootstrap.boot()

    runtime_kernel = (
        kernel.container.get(
            "runtime_kernel"
        )
    )

    # Count threads before attempting second start
    threads_before = [
        t
        for t in threading.enumerate()
        if "nexora-scheduler-poller" in t.name
    ]

    # Try to start again (should be idempotent)
    started = runtime_kernel.start_scheduler_lifecycle()

    assert started is False, (
        "Second start should return False (already running)"
    )

    # Count threads after attempting second start
    threads_after = [
        t
        for t in threading.enumerate()
        if "nexora-scheduler-poller" in t.name
    ]

    # Thread count should not increase
    assert len(threads_after) == len(threads_before), (
        f"Thread count should not increase on idempotent start. "
        f"Before: {len(threads_before)}, After: {len(threads_after)}"
    )

    # Clean up
    runtime_kernel.stop_scheduler_lifecycle(
        timeout=2.0
    )
