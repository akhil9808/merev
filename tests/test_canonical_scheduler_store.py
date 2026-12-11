from __future__ import annotations

from pathlib import Path

from core.scheduler.canonical_scheduler_store import (
    CanonicalSchedulerStore,
)


def make_store(tmp_path: Path) -> CanonicalSchedulerStore:
    return CanonicalSchedulerStore(
        db_path=str(
            tmp_path / "scheduler.db"
        )
    )


def test_create_and_get(tmp_path):

    store = make_store(tmp_path)

    record = store.create(
        session_id="session-001",
        query_string="check project",
        due_at=100.0,
        schedule_id="schedule-001",
    )

    assert record["schedule_id"] == "schedule-001"
    assert record["session_id"] == "session-001"
    assert record["status"] == "pending"
    assert record["attempt_count"] == 0

    loaded = store.get(
        "schedule-001"
    )

    assert loaded == record

    store.close()


def test_list_due_orders_by_due_at(tmp_path):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="later",
        due_at=30.0,
        schedule_id="schedule-later",
    )

    store.create(
        session_id="session-001",
        query_string="earlier",
        due_at=10.0,
        schedule_id="schedule-earlier",
    )

    due = store.list_due(
        now=20.0
    )

    assert [
        item["schedule_id"]
        for item in due
    ] == [
        "schedule-earlier"
    ]

    store.close()


def test_claim_due_is_atomic(tmp_path):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="claim me",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    first = store.claim_due(
        now=20.0
    )

    second = store.claim_due(
        now=20.0
    )

    assert first is not None
    assert first["schedule_id"] == "schedule-001"
    assert first["status"] == "claimed"
    assert first["attempt_count"] == 1

    assert second is None

    store.close()


def test_bind_execution_task_id(tmp_path):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="execute",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    store.claim_due(
        now=20.0
    )

    assert (
        store.bind_execution_task(
            "schedule-001",
            "task-001",
        )
        is True
    )

    assert (
        store.bind_execution_task(
            "schedule-001",
            "task-002",
        )
        is False
    )

    record = store.get(
        "schedule-001"
    )

    assert record["execution_task_id"] == "task-001"

    store.close()


def test_complete_requires_claimed(tmp_path):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="complete me",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    assert (
        store.mark_complete(
            "schedule-001"
        )
        is False
    )

    store.claim_due(
        now=20.0
    )

    assert (
        store.mark_complete(
            "schedule-001",
            execution_task_id="task-001",
        )
        is True
    )

    record = store.get(
        "schedule-001"
    )

    assert record["status"] == "completed"
    assert record["execution_task_id"] == "task-001"

    store.close()


def test_failure_and_cancel(tmp_path):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="fail me",
        due_at=10.0,
        schedule_id="schedule-fail",
    )

    store.claim_due(
        now=20.0
    )

    assert (
        store.mark_failed(
            "schedule-fail",
            error="test failure",
        )
        is True
    )

    failed = store.get(
        "schedule-fail"
    )

    assert failed["status"] == "failed"
    assert failed["last_error"] == "test failure"

    store.create(
        session_id="session-001",
        query_string="cancel me",
        due_at=10.0,
        schedule_id="schedule-cancel",
    )

    assert (
        store.cancel(
            "schedule-cancel"
        )
        is True
    )

    cancelled = store.get(
        "schedule-cancel"
    )

    assert cancelled["status"] == "cancelled"

    store.close()


def test_persistence_survives_reopen(tmp_path):

    db_path = str(
        tmp_path / "scheduler.db"
    )

    store = CanonicalSchedulerStore(
        db_path=db_path
    )

    store.create(
        session_id="session-001",
        query_string="persist me",
        due_at=1000.0,
        schedule_id="schedule-001",
    )

    store.close()

    reopened = CanonicalSchedulerStore(
        db_path=db_path
    )

    record = reopened.get(
        "schedule-001"
    )

    assert record is not None
    assert record["query_string"] == "persist me"
    assert record["status"] == "pending"

    reopened.close()


def test_stale_claim_is_recovered(tmp_path):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="recover me",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    store.claim_due(
        now=20.0
    )

    result = store.recover_stale_claims(
        stale_after_seconds=5.0,
        max_attempts=3,
        now=30.0,
    )

    assert result == {
        "recovered": 1,
        "failed": 0,
    }

    record = store.get(
        "schedule-001"
    )

    assert record["status"] == "pending"
    assert record["session_id"] == "session-001"
    assert record["query_string"] == "recover me"
    assert record["attempt_count"] == 1

    store.close()


def test_fresh_claim_is_not_recovered(tmp_path):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="keep claimed",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    store.claim_due(
        now=20.0
    )

    result = store.recover_stale_claims(
        stale_after_seconds=20.0,
        max_attempts=3,
        now=25.0,
    )

    assert result == {
        "recovered": 0,
        "failed": 0,
    }

    record = store.get(
        "schedule-001"
    )

    assert record["status"] == "claimed"

    store.close()


def test_stale_claim_with_execution_task_does_not_replay(
    tmp_path,
):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="do not replay",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    store.claim_due(
        now=20.0
    )

    assert store.bind_execution_task(
        "schedule-001",
        "task-001",
        now=20.0,
    )

    result = store.recover_stale_claims(
        stale_after_seconds=5.0,
        max_attempts=3,
        now=30.0,
    )

    assert result == {
        "recovered": 0,
        "failed": 1,
    }

    record = store.get(
        "schedule-001"
    )

    assert record["status"] == "failed"
    assert record["execution_task_id"] == "task-001"
    assert (
        "cannot be automatically replayed"
        in record["last_error"]
    )

    store.close()


def test_stale_claim_reaches_retry_limit(
    tmp_path,
):

    store = make_store(tmp_path)

    store.create(
        session_id="session-001",
        query_string="retry limit",
        due_at=10.0,
        schedule_id="schedule-001",
    )

    store.claim_due(
        now=20.0
    )

    with store._lock:
        store._conn.execute(
            """
            UPDATE schedules
            SET attempt_count = 3,
                updated_at = 10
            WHERE schedule_id = ?
            """,
            ("schedule-001",),
        )
        store._conn.commit()

    result = store.recover_stale_claims(
        stale_after_seconds=5.0,
        max_attempts=3,
        now=20.0,
    )

    assert result == {
        "recovered": 0,
        "failed": 1,
    }

    record = store.get(
        "schedule-001"
    )

    assert record["status"] == "failed"
    assert "stale" in (
        record["last_error"].lower()
    )

    store.close()


def test_recovery_preserves_identity(
    tmp_path,
):

    store = make_store(tmp_path)

    store.create(
        session_id="session-stable",
        query_string="identity",
        due_at=10.0,
        schedule_id="schedule-stable",
    )

    store.claim_due(
        now=20.0
    )

    result = store.recover_stale_claims(
        stale_after_seconds=5.0,
        max_attempts=3,
        now=30.0,
    )

    assert result["recovered"] == 1

    record = store.get(
        "schedule-stable"
    )

    assert record["schedule_id"] == "schedule-stable"
    assert record["session_id"] == "session-stable"

    store.close()

