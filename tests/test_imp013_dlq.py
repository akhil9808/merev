import json
from pathlib import Path
from uuid import uuid4

import pytest

from core.events.dlq import DeadLetterQueue
from core.events.schemas import Event, EventType


class ExampleSubscriber:
    pass


def _event() -> Event:
    return Event(
        event_id=uuid4(),
        event_type=EventType.TASK_FAILED,
        timestamp=1.0,
        task_id=uuid4(),
        session_id=uuid4(),
        producer="tests.test_imp013_dlq",
        payload={
            "reason": "delivery failure",
        },
        metadata={
            "source": "unit-test",
        },
        correlation_id=uuid4(),
        causation_id=uuid4(),
    )


def test_dlq_uses_expected_default_storage_path():
    queue = DeadLetterQueue()

    assert queue.storage_directory == (
        Path("data")
        / "events"
        / "dlq"
    )


def test_dlq_store_persists_standard_json(tmp_path):
    queue = DeadLetterQueue(tmp_path)
    event = _event()

    error = RuntimeError(
        "subscriber failed"
    )

    assert queue.store(
        event,
        ExampleSubscriber(),
        error,
    ) is True

    files = list(
        tmp_path.glob("*.json")
    )

    assert len(files) == 1

    document = json.loads(
        files[0].read_text(
            encoding="utf-8"
        )
    )

    assert document["event"]["event_id"] == str(
        event.event_id
    )

    assert document["event"]["event_type"] == (
        EventType.TASK_FAILED.value
    )


def test_dlq_attaches_required_failure_metadata(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)
    event = _event()

    try:
        raise RuntimeError(
            "subscriber exploded"
        )
    except RuntimeError as error:
        queue.store(
            event,
            ExampleSubscriber(),
            error,
        )

    files = list(
        tmp_path.glob("*.json")
    )

    document = json.loads(
        files[0].read_text(
            encoding="utf-8"
        )
    )

    metadata = document[
        "failure_metadata"
    ]

    assert metadata[
        "subscriber_class"
    ] == "ExampleSubscriber"

    assert isinstance(
        metadata["failure_timestamp"],
        float,
    )

    assert metadata[
        "failure_timestamp"
    ] > 0

    assert (
        "RuntimeError"
        in metadata[
            "error_stack_trace"
        ]
    )

    assert (
        "subscriber exploded"
        in metadata[
            "error_stack_trace"
        ]
    )


def test_dlq_retrieves_persisted_event(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)
    event = _event()

    queue.store(
        event,
        ExampleSubscriber(),
        RuntimeError("failure"),
    )

    retrieved = queue.retrieve()

    assert retrieved == [event]


def test_dlq_preserves_correlation_and_causation_ids(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)
    event = _event()

    queue.store(
        event,
        ExampleSubscriber(),
        RuntimeError("failure"),
    )

    retrieved = queue.retrieve()

    assert len(retrieved) == 1

    restored = retrieved[0]

    assert (
        restored.correlation_id
        == event.correlation_id
    )

    assert (
        restored.causation_id
        == event.causation_id
    )


def test_dlq_supports_multiple_failed_events(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)

    first = _event()
    second = _event()

    queue.store(
        first,
        ExampleSubscriber(),
        RuntimeError("first"),
    )

    queue.store(
        second,
        ExampleSubscriber(),
        RuntimeError("second"),
    )

    retrieved = queue.retrieve()

    assert {
        event.event_id
        for event in retrieved
    } == {
        first.event_id,
        second.event_id,
    }


def test_dlq_empty_storage_returns_empty_list(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)

    assert queue.retrieve() == []


def test_dlq_skips_corrupt_json_entries(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)

    event = _event()

    queue.store(
        event,
        ExampleSubscriber(),
        RuntimeError("failure"),
    )

    corrupt = (
        tmp_path
        / "corrupt.json"
    )

    corrupt.write_text(
        "{invalid json",
        encoding="utf-8",
    )

    retrieved = queue.retrieve()

    assert retrieved == [event]


def test_dlq_rejects_non_event_payload(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)

    with pytest.raises(TypeError):
        queue.store(
            {"not": "event"},
            ExampleSubscriber(),
            RuntimeError("failure"),
        )


def test_dlq_rejects_non_exception_error(
    tmp_path,
):
    queue = DeadLetterQueue(tmp_path)

    with pytest.raises(TypeError):
        queue.store(
            _event(),
            ExampleSubscriber(),
            "not an exception",
        )


def test_dlq_has_no_forbidden_architecture_imports():
    source = (
        Path("core/events/dlq.py")
        .read_text(
            encoding="utf-8-sig"
        )
    )

    forbidden = (
        "kernel.execution",
        "kernel.planner",
        "core.kernel.execution",
        "core.kernel.planner",
        "tools",
        "providers",
    )

    for dependency in forbidden:
        assert (
            f"import {dependency}"
            not in source
        )

        assert (
            f"from {dependency}"
            not in source
        )