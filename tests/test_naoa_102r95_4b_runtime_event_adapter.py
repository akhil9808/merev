import uuid

from core.events.schemas import EventType
from core.runtime.runtime_event_adapter import (
    RuntimeEventAdapter,
)


class FakeRuntime:

    task_id = "browser_agent_929a7248"
    task_name = "browser_agent"
    status = "running"

    def to_dict(self):
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "status": self.status,
        }


def test_runtime_task_uuid_is_stable():
    first = RuntimeEventAdapter.canonical_task_id(
        "browser_agent_929a7248"
    )

    second = RuntimeEventAdapter.canonical_task_id(
        "browser_agent_929a7248"
    )

    assert isinstance(
        first,
        uuid.UUID,
    )

    assert first == second


def test_runtime_event_mapping():
    assert (
        RuntimeEventAdapter.event_type_for(
            "runtime_started"
        )
        is EventType.TASK_STARTED
    )

    assert (
        RuntimeEventAdapter.event_type_for(
            "runtime_completed"
        )
        is EventType.TASK_COMPLETED
    )

    assert (
        RuntimeEventAdapter.event_type_for(
            "runtime_failed"
        )
        is EventType.TASK_FAILED
    )

    assert (
        RuntimeEventAdapter.event_type_for(
            "runtime_warning"
        )
        is EventType.SYSTEM_WARNING
    )


def test_runtime_only_events_are_not_mapped():
    assert (
        RuntimeEventAdapter.event_type_for(
            "runtime_created"
        )
        is None
    )

    assert (
        RuntimeEventAdapter.event_type_for(
            "runtime_recovered"
        )
        is None
    )

    assert (
        RuntimeEventAdapter.event_type_for(
            "runtime_heartbeat"
        )
        is None
    )


def test_canonical_event_matches_imp013_contract():
    runtime = FakeRuntime()

    event = RuntimeEventAdapter.to_event(
        event_name="runtime_started",
        runtime=runtime,
    )

    assert event is not None

    assert isinstance(
        event.event_id,
        uuid.UUID,
    )

    assert (
        event.event_type
        is EventType.TASK_STARTED
    )

    assert isinstance(
        event.task_id,
        uuid.UUID,
    )

    assert isinstance(
        event.session_id,
        uuid.UUID,
    )

    assert isinstance(
        event.correlation_id,
        uuid.UUID,
    )

    assert isinstance(
        event.causation_id,
        uuid.UUID,
    )

    assert (
        event.correlation_id
        == event.task_id
    )

    assert (
        event.producer
        == "core.runtime.runtime_kernel.RuntimeKernel"
    )

    assert (
        event.payload["runtime_id"]
        == runtime.task_id
    )

    assert (
        event.metadata["source"]
        == "RuntimeKernel"
    )

    assert (
        event.metadata["runtime_id"]
        == runtime.task_id
    )


def test_event_id_is_unique():
    runtime = FakeRuntime()

    first = RuntimeEventAdapter.to_event(
        event_name="runtime_started",
        runtime=runtime,
    )

    second = RuntimeEventAdapter.to_event(
        event_name="runtime_started",
        runtime=runtime,
    )

    assert first.event_id != second.event_id