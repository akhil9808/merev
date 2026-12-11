import os
import sys
import time

sys.path.insert(
    0,
    os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            ".."
        )
    )
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.runtime_monitor import (
    RuntimeMonitor
)

from core.runtime.runtime_registry import (
    RuntimeRegistry
)


# ---------------------------------------------------------
# HELPERS
# ---------------------------------------------------------

def section(title: str):

    print()
    print("=" * 50)
    print(f"  {title}")
    print("=" * 50)


def check(label: str, condition: bool):

    status = "PASS" if condition else "FAIL"

    print(f"  [{status}] {label}")

    if not condition:

        raise AssertionError(
            f"Test failed: {label}"
        )


# ---------------------------------------------------------
# TESTS
# ---------------------------------------------------------

def test_monitor_clean_state():

    section("Monitor Clean State")

    kernel = RuntimeKernel()

    kernel.boot()

    monitor = RuntimeMonitor(
        kernel=kernel,
        heartbeat_timeout=300,
        stuck_timeout_minutes=60,
    )

    result = monitor.poll()

    check(
        "Poll returns dict",
        isinstance(result, dict)
    )

    check(
        "Poll has heartbeat_failures key",
        "heartbeat_failures" in result
    )

    check(
        "Poll has stuck_runtimes key",
        "stuck_runtimes" in result
    )

    check(
        "Poll has stale_runtimes key",
        "stale_runtimes" in result
    )


def test_detect_heartbeat_failure():

    section("Detect Heartbeat Failure")

    kernel = RuntimeKernel()

    kernel.boot()

    runtime = kernel.create_runtime(
        task_name="hb_test_agent"
    )

    kernel.start_runtime(runtime)

    runtime.last_heartbeat = (
        time.time() - 400
    )

    kernel.runtime_manager.update_runtime(
        runtime
    )

    monitor = RuntimeMonitor(
        kernel=kernel,
        heartbeat_timeout=300,
        stuck_timeout_minutes=9999,
    )

    failures = (
        monitor.detect_heartbeat_failures()
    )

    check(
        "Heartbeat failure detected",
        len(failures) >= 1
    )

    ids = [r.task_id for r in failures]

    check(
        "Correct runtime flagged",
        runtime.task_id in ids
    )

    kernel.fail_runtime(
        runtime,
        "cleanup"
    )


def test_detect_stuck_runtime():

    section("Detect Stuck Runtime")

    kernel = RuntimeKernel()

    kernel.boot()

    runtime = kernel.create_runtime(
        task_name="stuck_test_agent"
    )

    kernel.start_runtime(runtime)

    runtime.started_at = (
        time.time() - (70 * 60)
    )

    kernel.runtime_manager.update_runtime(
        runtime
    )

    monitor = RuntimeMonitor(
        kernel=kernel,
        heartbeat_timeout=9999,
        stuck_timeout_minutes=60,
    )

    stuck = monitor.detect_stuck_runtimes()

    check(
        "Stuck runtime detected",
        len(stuck) >= 1
    )

    ids = [r.task_id for r in stuck]

    check(
        "Correct runtime in stuck list",
        runtime.task_id in ids
    )

    kernel.fail_runtime(
        runtime,
        "cleanup"
    )


def test_poll_marks_stuck_as_failed():

    section("Poll Marks Stuck Runtime as Failed")

    kernel = RuntimeKernel()

    kernel.boot()

    runtime = kernel.create_runtime(
        task_name="poll_stuck_agent"
    )

    kernel.start_runtime(runtime)

    runtime.started_at = (
        time.time() - (90 * 60)
    )

    kernel.runtime_manager.update_runtime(
        runtime
    )

    monitor = RuntimeMonitor(
        kernel=kernel,
        heartbeat_timeout=9999,
        stuck_timeout_minutes=60,
    )

    warnings_received = []

    kernel.event_bus.subscribe(
        "runtime_warning",
        lambda p: warnings_received.append(p)
    )

    failed_received = []

    kernel.event_bus.subscribe(
        "runtime_failed",
        lambda p: failed_received.append(p)
    )

    monitor.poll()

    check(
        "Warning event emitted",
        len(warnings_received) >= 1
    )

    check(
        "runtime_failed event emitted",
        len(failed_received) >= 1
    )

    registry = RuntimeRegistry()

    updated = registry.get_runtime(
        runtime.task_id
    )

    check(
        "Runtime status is failed",
        updated.status == "failed"
    )


def test_monitor_summary():

    section("Monitor Summary")

    kernel = RuntimeKernel()

    kernel.boot()

    monitor = RuntimeMonitor(
        kernel=kernel,
    )

    summary = monitor.summary()

    check(
        "Summary has active_runtimes",
        "active_runtimes" in summary
    )

    check(
        "Summary has heartbeat_failures",
        "heartbeat_failures" in summary
    )

    check(
        "Summary has stuck_runtimes",
        "stuck_runtimes" in summary
    )

    check(
        "Summary has warning_counts",
        "warning_counts" in summary
    )


def test_warning_count_cap():

    section("Warning Count Cap")

    kernel = RuntimeKernel()

    kernel.boot()

    runtime = kernel.create_runtime(
        task_name="warn_cap_agent"
    )

    kernel.start_runtime(runtime)

    runtime.last_heartbeat = (
        time.time() - 9999
    )

    kernel.runtime_manager.update_runtime(
        runtime
    )

    monitor = RuntimeMonitor(
        kernel=kernel,
        heartbeat_timeout=1,
        stuck_timeout_minutes=9999,
    )

    warnings_received = []

    kernel.event_bus.subscribe(
        "runtime_warning",
        lambda p: warnings_received.append(p)
    )

    for _ in range(10):

        monitor.detect_heartbeat_failures()

        monitor._handle_heartbeat_failures(
            monitor.detect_heartbeat_failures()
        )

    cap = monitor._warning_counts.get(
        runtime.task_id,
        0
    )

    check(
        "Warning count does not exceed cap",
        cap <= 5
    )

    kernel.fail_runtime(
        runtime,
        "cleanup"
    )


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

if __name__ == "__main__":

    print()
    print("Running: test_runtime_monitor.py")

    test_monitor_clean_state()
    test_detect_heartbeat_failure()
    test_detect_stuck_runtime()
    test_poll_marks_stuck_as_failed()
    test_monitor_summary()
    test_warning_count_cap()

    print()
    print("All tests passed.")
