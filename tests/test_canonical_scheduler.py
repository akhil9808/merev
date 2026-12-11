from __future__ import annotations

from core.scheduler.canonical_scheduler import (
    CanonicalScheduler,
)
from core.scheduler.canonical_scheduler_store import (
    CanonicalSchedulerStore,
)


def make_scheduler(tmp_path):

    store = CanonicalSchedulerStore(
        db_path=str(
            tmp_path / "scheduler.db"
        )
    )

    return (
        CanonicalScheduler(store),
        store,
    )


def test_scheduler_requires_store():

    try:
        CanonicalScheduler(None)
    except TypeError:
        return

    raise AssertionError(
        "CanonicalScheduler must require CanonicalSchedulerStore."
    )


def test_create_schedule_delegates(tmp_path):

    scheduler, store = make_scheduler(
        tmp_path
    )

    record = scheduler.create_schedule(
        session_id="session-001",
        query_string="check project",
        due_at=100.0,
        schedule_id="schedule-001",
    )

    assert record["schedule_id"] == "schedule-001"
    assert record["session_id"] == "session-001"
    assert record["status"] == "pending"

    store.close()


def test_claim_and_complete(tmp_path):

    scheduler, store = make_scheduler(
        tmp_path
    )

    scheduler.create_schedule(
        session_id="session-001",
        query_string="execute later",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    claimed = scheduler.claim_due(
        now=20.0
    )

    assert claimed is not None
    assert claimed["status"] == "claimed"

    assert (
        scheduler.complete_schedule(
            "schedule-001",
            execution_task_id="task-001",
        )
        is True
    )

    record = scheduler.get_schedule(
        "schedule-001"
    )

    assert record["status"] == "completed"
    assert record["execution_task_id"] == "task-001"

    store.close()


def test_cancel(tmp_path):

    scheduler, store = make_scheduler(
        tmp_path
    )

    scheduler.create_schedule(
        session_id="session-001",
        query_string="cancel later",
        due_at=100.0,
        schedule_id="schedule-001",
    )

    assert (
        scheduler.cancel_schedule(
            "schedule-001"
        )
        is True
    )

    record = scheduler.get_schedule(
        "schedule-001"
    )

    assert record["status"] == "cancelled"

    store.close()


def test_failure(tmp_path):

    scheduler, store = make_scheduler(
        tmp_path
    )

    scheduler.create_schedule(
        session_id="session-001",
        query_string="fail later",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    scheduler.claim_due(
        now=20.0
    )

    assert (
        scheduler.fail_schedule(
            "schedule-001",
            error="execution failure",
        )
        is True
    )

    record = scheduler.get_schedule(
        "schedule-001"
    )

    assert record["status"] == "failed"
    assert record["last_error"] == "execution failure"

    store.close()


def test_summary(tmp_path):

    scheduler, store = make_scheduler(
        tmp_path
    )

    scheduler.create_schedule(
        session_id="session-001",
        query_string="one",
        due_at=100.0,
        schedule_id="schedule-001",
    )

    summary = scheduler.summary()

    assert summary["pending"] == 1
    assert summary["total"] == 1

    store.close()
