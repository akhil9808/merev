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

from core.runtime.runtime_queue import (
    RuntimeQueue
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

def test_enqueue_and_pending():

    section("Enqueue and Pending Count")

    queue = RuntimeQueue()

    queue.clear()

    task = queue.enqueue(
        agent_name="test_agent",
        worker_name="echo_worker",
        metadata={"test": True},
    )

    check(
        "Task has task_id",
        bool(task.task_id)
    )

    check(
        "Task status is pending",
        task.status == "pending"
    )

    count = queue.pending_count()

    check(
        "Pending count is 1",
        count == 1
    )

    queue.clear()


def test_dequeue():

    section("Dequeue")

    queue = RuntimeQueue()

    queue.clear()

    queue.enqueue(
        agent_name="agent_a",
        worker_name="worker_a",
    )

    queue.enqueue(
        agent_name="agent_b",
        worker_name="worker_b",
    )

    first = queue.dequeue()

    check(
        "Dequeued task is not None",
        first is not None
    )

    check(
        "Dequeued first task is agent_a",
        first.agent_name == "agent_a"
    )

    check(
        "Dequeued task status is scheduled",
        first.status == "scheduled"
    )

    second = queue.dequeue()

    check(
        "Second dequeue returns agent_b",
        second.agent_name == "agent_b"
    )

    empty = queue.dequeue()

    check(
        "Third dequeue returns None",
        empty is None
    )

    queue.clear()


def test_mark_completed():

    section("Mark Completed")

    queue = RuntimeQueue()

    queue.clear()

    task = queue.enqueue(
        agent_name="agent_x",
        worker_name="worker_x",
    )

    queue.dequeue()

    result = queue.mark_completed(task.task_id)

    check(
        "mark_completed returns True",
        result is True
    )

    updated = queue.get_task(task.task_id)

    check(
        "Task status is completed",
        updated.status == "completed"
    )

    queue.clear()


def test_mark_failed_with_retry():

    section("Mark Failed with Retry")

    queue = RuntimeQueue()

    queue.clear()

    task = queue.enqueue(
        agent_name="retry_agent",
        worker_name="retry_worker",
        max_retries=2,
    )

    queue.dequeue()

    queue.mark_failed(
        task.task_id,
        "First failure"
    )

    updated = queue.get_task(task.task_id)

    check(
        "Task retry_count is 1 after first failure",
        updated.retry_count == 1
    )

    check(
        "Task status is pending after retry",
        updated.status == "pending"
    )

    queue.dequeue()

    queue.mark_failed(
        task.task_id,
        "Second failure"
    )

    updated = queue.get_task(task.task_id)

    check(
        "Task retry_count is 2 after second failure",
        updated.retry_count == 2
    )

    queue.dequeue()

    queue.mark_failed(
        task.task_id,
        "Third failure"
    )

    updated = queue.get_task(task.task_id)

    check(
        "Task status is failed after max retries",
        updated.status == "failed"
    )

    queue.clear()


def test_purge_completed():

    section("Purge Completed")

    queue = RuntimeQueue()

    queue.clear()

    t1 = queue.enqueue(
        agent_name="purge_agent_1",
        worker_name="w1",
    )

    t2 = queue.enqueue(
        agent_name="purge_agent_2",
        worker_name="w2",
    )

    queue.dequeue()

    queue.mark_completed(t1.task_id)

    removed = queue.purge_completed()

    check(
        "Purge removed 1 completed task",
        removed == 1
    )

    remaining = queue.list_all()

    check(
        "Remaining tasks do not include completed",
        all(
            t.task_id != t1.task_id
            for t in remaining
        )
    )

    queue.clear()


def test_persistence():

    section("Persistence")

    queue1 = RuntimeQueue()

    queue1.clear()

    queue1.enqueue(
        agent_name="persist_agent",
        worker_name="persist_worker",
    )

    queue2 = RuntimeQueue()

    count = queue2.pending_count()

    check(
        "Reloaded queue has 1 pending task",
        count == 1
    )

    queue2.clear()


def test_peek():

    section("Peek")

    queue = RuntimeQueue()

    queue.clear()

    queue.enqueue(
        agent_name="peek_agent",
        worker_name="peek_worker",
    )

    peeked = queue.peek()

    check(
        "Peek returns a task",
        peeked is not None
    )

    check(
        "Peek does not change status",
        peeked.status == "pending"
    )

    check(
        "Pending count still 1 after peek",
        queue.pending_count() == 1
    )

    queue.clear()


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

if __name__ == "__main__":

    print()
    print("Running: test_runtime_queue.py")

    test_enqueue_and_pending()
    test_dequeue()
    test_mark_completed()
    test_mark_failed_with_retry()
    test_purge_completed()
    test_persistence()
    test_peek()

    print()
    print("All tests passed.")
