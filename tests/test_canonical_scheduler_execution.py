from __future__ import annotations

from datetime import datetime, timezone

from api.contracts import (
    APIStatus,
    CanonicalAPIResponse,
)
from core.scheduler.canonical_scheduler import (
    CanonicalScheduler,
)
from core.scheduler.canonical_scheduler_store import (
    CanonicalSchedulerStore,
)


class FakeCheckpointManager:

    def __init__(self):
        self.created = []

    def create_task(self, goal):
        task_id = "execution-task-001"
        self.created.append(
            (goal, task_id)
        )
        return task_id


class FakeExecutionGateway:

    def __init__(self):
        self.calls = []

    def __call__(
        self,
        request,
        execution_task_id,
    ):
        self.calls.append(
            (
                request,
                execution_task_id,
            )
        )

        return CanonicalAPIResponse(
            task_id="response-task-001",
            status=APIStatus.COMPLETED,
            result_payload="scheduled-result",
            response_timestamp=datetime.now(
                timezone.utc
            ),
        )


class FakeFailingExecutionGateway:

    def __call__(
        self,
        request,
        execution_task_id,
    ):
        return CanonicalAPIResponse(
            task_id="response-task-002",
            status=APIStatus.FAILED,
            result_payload={
                "error": "scheduled execution failed"
            },
            response_timestamp=datetime.now(
                timezone.utc
            ),
        )


def make_components(
    tmp_path,
    gateway,
):

    store = CanonicalSchedulerStore(
        db_path=str(
            tmp_path / "scheduler.db"
        )
    )

    checkpoints = FakeCheckpointManager()

    scheduler = CanonicalScheduler(
        store=store,
        checkpoint_manager=checkpoints,
        execution_gateway=gateway,
    )

    return (
        scheduler,
        store,
        checkpoints,
    )


def test_execute_due_completed(
    tmp_path,
):

    gateway = FakeExecutionGateway()

    (
        scheduler,
        store,
        checkpoints,
    ) = make_components(
        tmp_path,
        gateway,
    )

    scheduler.create_schedule(
        schedule_id="schedule-001",
        session_id="session-001",
        query_string="scheduled work",
        due_at=10.0,
    )

    result = scheduler.execute_due(
        now=20.0
    )

    assert result["schedule_id"] == (
        "schedule-001"
    )

    assert result["session_id"] == (
        "session-001"
    )

    assert result["execution_task_id"] == (
        "execution-task-001"
    )

    assert result["status"] == "completed"

    assert result["result"] == (
        "scheduled-result"
    )

    assert checkpoints.created == [
        (
            "scheduled work",
            "execution-task-001",
        )
    ]

    assert len(gateway.calls) == 1

    request, execution_task_id = (
        gateway.calls[0]
    )

    assert request.query_string == (
        "scheduled work"
    )

    assert request.session_id == (
        "session-001"
    )

    assert execution_task_id == (
        "execution-task-001"
    )

    record = scheduler.get_schedule(
        "schedule-001"
    )

    assert record["status"] == "completed"
    assert record["execution_task_id"] == (
        "execution-task-001"
    )

    store.close()


def test_execute_due_when_nothing_is_due(
    tmp_path,
):

    gateway = FakeExecutionGateway()

    (
        scheduler,
        store,
        checkpoints,
    ) = make_components(
        tmp_path,
        gateway,
    )

    scheduler.create_schedule(
        schedule_id="future-001",
        session_id="session-001",
        query_string="future work",
        due_at=100.0,
    )

    assert (
        scheduler.execute_due(
            now=20.0
        )
        is None
    )

    assert checkpoints.created == []
    assert gateway.calls == []

    store.close()


def test_execute_due_failed_response(
    tmp_path,
):

    (
        scheduler,
        store,
        checkpoints,
    ) = make_components(
        tmp_path,
        FakeFailingExecutionGateway(),
    )

    scheduler.create_schedule(
        schedule_id="schedule-fail",
        session_id="session-002",
        query_string="fail scheduled work",
        due_at=10.0,
    )

    result = scheduler.execute_due(
        now=20.0
    )

    assert result["status"] == "failed"

    assert result["execution_task_id"] == (
        "execution-task-001"
    )

    record = scheduler.get_schedule(
        "schedule-fail"
    )

    assert record["status"] == "failed"

    assert record["execution_task_id"] == (
        "execution-task-001"
    )

    store.close()


def test_execute_due_preserves_single_execution_identity(
    tmp_path,
):

    gateway = FakeExecutionGateway()

    (
        scheduler,
        store,
        checkpoints,
    ) = make_components(
        tmp_path,
        gateway,
    )

    scheduler.create_schedule(
        schedule_id="schedule-identity",
        session_id="session-identity",
        query_string="identity test",
        due_at=10.0,
    )

    scheduler.execute_due(
        now=20.0
    )

    record = scheduler.get_schedule(
        "schedule-identity"
    )

    assert record["execution_task_id"] == (
        checkpoints.created[0][1]
    )

    assert gateway.calls[0][1] == (
        record["execution_task_id"]
    )

    store.close()
