import os
import sys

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

from core.runtime.runtime_queue import (
    RuntimeQueue
)

from core.runtime.runtime_scheduler import (
    RuntimeScheduler
)

from core.runtime.task_runtime import (
    TaskRuntime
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
# SAMPLE WORKERS
# ---------------------------------------------------------

def echo_worker(
    runtime: TaskRuntime,
    message: str = "hello",
):

    print(
        f"  [echo_worker] {runtime.task_id}: "
        f"{message}"
    )

    return {"echoed": message}


def fail_worker(
    runtime: TaskRuntime,
):

    raise RuntimeError(
        "Intentional failure for test"
    )


# ---------------------------------------------------------
# TESTS
# ---------------------------------------------------------

def test_register_worker():

    section("Register Worker")

    kernel = RuntimeKernel()

    kernel.boot()

    queue = RuntimeQueue()

    queue.clear()

    scheduler = RuntimeScheduler(
        kernel=kernel,
        queue=queue,
    )

    scheduler.register_worker(
        "echo_worker",
        echo_worker
    )

    status = scheduler.status()

    check(
        "Worker is registered",
        "echo_worker" in status["registered_workers"]
    )

    queue.clear()


def test_dispatch_single_task():

    section("Dispatch Single Task")

    kernel = RuntimeKernel()

    kernel.boot()

    queue = RuntimeQueue()

    queue.clear()

    scheduler = RuntimeScheduler(
        kernel=kernel,
        queue=queue,
    )

    scheduler.register_worker(
        "echo_worker",
        echo_worker
    )

    queue.enqueue(
        agent_name="test_agent",
        worker_name="echo_worker",
        kwargs={"message": "dispatch_test"},
    )

    result = scheduler.run_once()

    check(
        "run_once dispatched 1 task",
        result["dispatched"] == 1
    )

    check(
        "No pending tasks remain",
        result["pending"] == 0
    )

    queue.clear()


def test_dispatch_unknown_worker():

    section("Dispatch Unknown Worker")

    kernel = RuntimeKernel()

    kernel.boot()

    queue = RuntimeQueue()

    queue.clear()

    scheduler = RuntimeScheduler(
        kernel=kernel,
        queue=queue,
    )

    queue.enqueue(
        agent_name="ghost_agent",
        worker_name="nonexistent_worker",
    )

    result = scheduler.run_once()

    check(
        "Dispatcher attempted the task",
        result["dispatched"] == 1
    )

    tasks = queue.list_all()

    failed = [
        t for t in tasks
        if t.status in ["pending", "failed"]
    ]

    check(
        "Task is retried or failed",
        len(failed) >= 1
    )

    queue.clear()


def test_max_concurrent_limit():

    section("Max Concurrent Limit")

    kernel = RuntimeKernel()

    kernel.boot()

    queue = RuntimeQueue()

    queue.clear()

    scheduler = RuntimeScheduler(
        kernel=kernel,
        queue=queue,
        max_concurrent=1,
    )

    scheduler.register_worker(
        "echo_worker",
        echo_worker
    )

    queue.enqueue(
        agent_name="agent_1",
        worker_name="echo_worker",
        kwargs={"message": "first"},
    )

    queue.enqueue(
        agent_name="agent_2",
        worker_name="echo_worker",
        kwargs={"message": "second"},
    )

    result = scheduler.run_once()

    check(
        "Dispatched at least 1 task",
        result["dispatched"] >= 1
    )

    check(
        "Did not exceed max_concurrent=1 tasks",
        result["dispatched"] <= 1
    )

    queue.clear()


def test_scheduler_status():

    section("Scheduler Status")

    kernel = RuntimeKernel()

    kernel.boot()

    queue = RuntimeQueue()

    queue.clear()

    scheduler = RuntimeScheduler(
        kernel=kernel,
        queue=queue,
        max_concurrent=3,
    )

    scheduler.register_worker(
        "echo_worker",
        echo_worker
    )

    status = scheduler.status()

    check(
        "Status has max_concurrent",
        status["max_concurrent"] == 3
    )

    check(
        "Status has registered_workers list",
        isinstance(
            status["registered_workers"],
            list
        )
    )

    check(
        "Status has pending_tasks",
        "pending_tasks" in status
    )

    queue.clear()


def test_failed_worker_retries():

    section("Failed Worker Retries")

    kernel = RuntimeKernel()

    kernel.boot()

    queue = RuntimeQueue()

    queue.clear()

    scheduler = RuntimeScheduler(
        kernel=kernel,
        queue=queue,
    )

    scheduler.register_worker(
        "fail_worker",
        fail_worker
    )

    queue.enqueue(
        agent_name="fail_agent",
        worker_name="fail_worker",
        max_retries=2,
    )

    scheduler.run_once()

    task = queue.list_all()[0]

    check(
        "Task retry_count incremented or failed",
        task.retry_count >= 1
        or task.status == "failed"
    )

    queue.clear()


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

if __name__ == "__main__":

    print()
    print("Running: test_runtime_scheduler.py")

    test_register_worker()
    test_dispatch_single_task()
    test_dispatch_unknown_worker()
    test_max_concurrent_limit()
    test_scheduler_status()
    test_failed_worker_retries()

    print()
    print("All tests passed.")
