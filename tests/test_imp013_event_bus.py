import ast
import json
import time
from pathlib import Path
from uuid import uuid4

from core.events.event_bus import EventBus
from core.events.schemas import Event, EventType


ROOT = Path(__file__).resolve().parents[1]
EVENT_BUS = ROOT / "core" / "events" / "event_bus.py"


class FakeDLQ:
    def __init__(self):
        self.events = []

    def store(
        self,
        event,
        subscriber_class=None,
        error=None,
        error_code=None,
    ):
        self.events.append(
            {
                "event": event,
                "subscriber_class": subscriber_class,
                "error": error,
                "error_code": error_code,
            }
        )

    def retrieve_events(self):
        return list(self.events)


def build_event(
    event_type=EventType.TASK_STARTED,
    *,
    task_id=None,
    timestamp=None,
):
    return Event(
        event_id=uuid4(),
        event_type=event_type,
        timestamp=time.time() if timestamp is None else timestamp,
        task_id=task_id or uuid4(),
        session_id=uuid4(),
        producer="tests.test_imp013_event_bus",
        payload={"value": 1},
        metadata={"test": True},
        correlation_id=uuid4(),
        causation_id=uuid4(),
    )


def wait_until(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)

    return predicate()


def test_public_contract_methods_exist():
    bus = EventBus(dlq=FakeDLQ())

    assert callable(bus.publish)
    assert callable(bus.subscribe)
    assert callable(bus.unsubscribe)
    assert callable(bus.retrieve_dlq_events)


def test_publish_is_asynchronous(tmp_path):
    received = []

    def listener(event):
        time.sleep(0.25)
        received.append(event)

    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "event_log.jsonl",
    )

    assert bus.subscribe("task.start", listener)

    event = build_event()
    started = time.monotonic()

    assert bus.publish(event)

    elapsed = time.monotonic() - started

    assert elapsed < 0.20
    assert wait_until(lambda: len(received) == 1)


def test_exact_topic_subscription(tmp_path):
    received = []

    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "event_log.jsonl",
    )

    bus.subscribe("task.start", received.append)

    event = build_event()

    assert bus.publish(event)
    assert wait_until(lambda: received == [event])


def test_wildcard_topic_subscription(tmp_path):
    received = []

    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "event_log.jsonl",
    )

    bus.subscribe("task.*", received.append)

    event = build_event(EventType.TASK_COMPLETED)

    assert bus.publish(event)
    assert wait_until(lambda: received == [event])


def test_unsubscribe_removes_listener(tmp_path):
    received = []

    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "event_log.jsonl",
    )

    listener = received.append

    assert bus.subscribe("task.start", listener)
    assert bus.unsubscribe("task.start", listener)

    assert bus.publish(build_event())

    time.sleep(0.05)

    assert received == []


def test_duplicate_subscription_is_rejected(tmp_path):
    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=tmp_path / "event_log.jsonl",
    )

    def listener(event):
        pass

    assert bus.subscribe("task.start", listener)
    assert not bus.subscribe("task.start", listener)


def test_subscriber_failure_retries_three_times_and_routes_dlq(tmp_path):
    dlq = FakeDLQ()
    attempts = []

    bus = EventBus(
        dlq=dlq,
        event_log_path=tmp_path / "event_log.jsonl",
    )

    bus.RETRY_DELAY_SECONDS = 0.01

    def failing_listener(event):
        attempts.append(event)
        raise RuntimeError("subscriber failure")

    bus.subscribe("task.start", failing_listener)

    event = build_event()

    assert bus.publish(event)
    assert wait_until(lambda: len(dlq.events) == 1)

    assert len(attempts) == 3
    assert dlq.events[0]["event"] == event
    assert (
        dlq.events[0]["error_code"]
        == "SUBSCRIBER_DELIVERY_FAILED"
    )


def test_listener_failure_does_not_block_sibling_listener(tmp_path):
    dlq = FakeDLQ()
    successful = []

    bus = EventBus(
        dlq=dlq,
        event_log_path=tmp_path / "event_log.jsonl",
    )

    bus.RETRY_DELAY_SECONDS = 0.01

    def failing_listener(event):
        raise RuntimeError("isolated failure")

    def successful_listener(event):
        successful.append(event)

    bus.subscribe("task.start", failing_listener)
    bus.subscribe("task.start", successful_listener)

    event = build_event()

    assert bus.publish(event)

    assert wait_until(
        lambda: successful == [event]
    )


def test_task_timestamp_order_violation_routes_to_dlq(tmp_path):
    dlq = FakeDLQ()
    task_id = uuid4()

    bus = EventBus(
        dlq=dlq,
        event_log_path=tmp_path / "event_log.jsonl",
    )

    newer = build_event(
        task_id=task_id,
        timestamp=20.0,
    )

    older = build_event(
        task_id=task_id,
        timestamp=10.0,
    )

    assert bus.publish(newer)
    assert not bus.publish(older)

    assert (
        dlq.events[-1]["error_code"]
        == "EVENT_ORDER_VIOLATION"
    )


def test_successful_delivery_appends_transaction_log(tmp_path):
    event_log = tmp_path / "event_log.jsonl"
    received = []

    bus = EventBus(
        dlq=FakeDLQ(),
        event_log_path=event_log,
    )

    bus.subscribe("task.start", received.append)

    event = build_event()

    assert bus.publish(event)
    assert wait_until(event_log.exists)

    assert wait_until(
        lambda: bool(
            event_log.read_text(
                encoding="utf-8"
            ).strip()
        )
    )

    records = [
        json.loads(line)
        for line in event_log.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    assert records

    record = records[-1]

    assert record["event_id"] == str(event.event_id)
    assert record["correlation_id"] == str(event.correlation_id)
    assert record["causation_id"] == str(event.causation_id)


def test_retrieve_dlq_events_uses_dlq_boundary(tmp_path):
    dlq = FakeDLQ()

    bus = EventBus(
        dlq=dlq,
        event_log_path=tmp_path / "event_log.jsonl",
    )

    event = build_event()

    dlq.store(
        event,
        error_code="TEST",
    )

    events = bus.retrieve_dlq_events()

    assert len(events) == 1


def test_event_bus_queue_capacity_contract():
    assert EventBus.MAX_TOPIC_CAPACITY == 5000


def test_event_bus_retry_contract():
    assert EventBus.MAX_DELIVERY_ATTEMPTS == 3
    assert EventBus.RETRY_DELAY_SECONDS == 1.0


def test_event_bus_has_no_forbidden_architecture_imports():
    source = EVENT_BUS.read_text(encoding="utf-8-sig")

    tree = ast.parse(
        source,
        filename=str(EVENT_BUS),
    )

    forbidden_prefixes = (
        "core.kernel.execution",
        "kernel.execution",
        "core.kernel.planner",
        "kernel.planner",
        "core.planning",
        "tools",
        "providers",
    )

    violations = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue

        for name in names:
            if name.startswith(forbidden_prefixes):
                violations.append(name)

    assert not violations, (
        f"Forbidden EventBus imports: {violations}"
    )


def test_event_bus_remains_transport_agnostic():
    source = EVENT_BUS.read_text(
        encoding="utf-8-sig"
    ).lower()

    forbidden_transports = (
        "import kafka",
        "from kafka",
        "import redis",
        "from redis",
        "import pika",
        "from pika",
        "rabbitmq",
    )

    assert not any(
        transport in source
        for transport in forbidden_transports
    )