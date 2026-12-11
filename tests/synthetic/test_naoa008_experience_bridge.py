import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from core.events.experience_subscriber import (
    ExperienceEventSubscriber,
)
from core.events.schemas import (
    Event,
    EventType,
)
from core.episodic.episodic_engine import (
    EpisodicEngine,
)
from core.episodic.episode_store import (
    EpisodeStore,
)


class FakeEventBus:

    def __init__(self):
        self.subscriptions = {}

    def subscribe(
        self,
        topic,
        listener,
    ):
        self.subscriptions.setdefault(
            topic,
            []
        ).append(listener)

        return True

    def unsubscribe(
        self,
        topic,
        listener,
    ):
        listeners = self.subscriptions.get(
            topic,
            []
        )

        if listener not in listeners:
            return False

        listeners.remove(listener)
        return True


def make_event(
    event_type,
    task_id,
    correlation_id,
):
    failed = (
        event_type
        is EventType.TASK_FAILED
    )

    return Event(
        event_id=uuid4(),
        event_type=event_type,
        timestamp=100.0,
        task_id=task_id,
        session_id=uuid4(),
        producer="test.runtime",
        payload={
            "runtime_id": "runtime-1",
            "task_id": str(task_id),
            "task_name": "Example task",
            "workspace_path": "D:/workspace",
            "status": (
                "failed"
                if failed
                else (
                    "completed"
                    if event_type
                    is EventType.TASK_COMPLETED
                    else "running"
                )
            ),
            "completed_at": (
                101.0
                if event_type
                is EventType.TASK_COMPLETED
                else 0.0
            ),
            "failed_at": (
                101.0
                if failed
                else 0.0
            ),
            "error_message": (
                "boom"
                if failed
                else ""
            ),
            "metadata": {},
        },
        metadata={
            "runtime_id": "runtime-1",
            "runtime_event": (
                "runtime_started"
                if event_type
                is EventType.TASK_STARTED
                else (
                    "runtime_failed"
                    if failed
                    else "runtime_completed"
                )
            ),
        },
        correlation_id=correlation_id,
        causation_id=uuid4(),
    )


def test_duplicate_start_is_idempotent():
    bus = FakeEventBus()
    engine = EpisodicEngine()

    engine.clear()

    subscriber = ExperienceEventSubscriber(
        event_bus=bus,
        episodic_engine=engine,
    )

    task_id = uuid4()
    correlation_id = uuid4()

    event = make_event(
        EventType.TASK_STARTED,
        task_id,
        correlation_id,
    )

    subscriber.handle_event(event)
    subscriber.handle_event(event)

    records = engine.store.get_all()

    assert len(records) == 1
    assert (
        records[0]["experience_status"]
        == "started"
    )


def test_duplicate_terminal_is_idempotent():
    bus = FakeEventBus()
    engine = EpisodicEngine()

    engine.clear()

    subscriber = ExperienceEventSubscriber(
        event_bus=bus,
        episodic_engine=engine,
    )

    task_id = uuid4()
    correlation_id = uuid4()

    started = make_event(
        EventType.TASK_STARTED,
        task_id,
        correlation_id,
    )

    completed = make_event(
        EventType.TASK_COMPLETED,
        task_id,
        correlation_id,
    )

    subscriber.handle_event(started)
    subscriber.handle_event(completed)
    subscriber.handle_event(completed)

    records = engine.store.get_all()

    assert len(records) == 1

    record = records[0]

    assert (
        record["experience_status"]
        == "completed"
    )

    assert (
        record["outcome"]
        == "completed"
    )

    assert len(
        record["evidence"]["events"]
    ) == 2

    event_ids = [
        item["provenance"]["event_id"]
        for item in record["evidence"]["events"]
    ]

    assert len(event_ids) == len(
        set(event_ids)
    )


def make_step_event(
    event_type,
    task_id,
    correlation_id,
    step,
    *,
    event_id=None,
):
    return Event(
        event_id=event_id or uuid4(),
        event_type=event_type,
        timestamp=100.0,
        task_id=task_id,
        session_id=uuid4(),
        producer="test.runtime",
        payload={
            "runtime_id": "runtime-1",
            "task_id": str(task_id),
            "task_name": "Example task",
            "step": step,
            "step_index": 0,
            "execution_id": "execution-1",
            "tool": "test.tool",
            "status": (
                "failed"
                if event_type is EventType.STEP_FAILED
                else "completed"
            ),
            "metadata": {},
        },
        metadata={
            "runtime_id": "runtime-1",
            "runtime_event": (
                "runtime_step_failed"
                if event_type is EventType.STEP_FAILED
                else "runtime_step_completed"
            ),
        },
        correlation_id=correlation_id,
        causation_id=uuid4(),
    )


def test_runtime_step_sequence_preserves_repeated_actions_and_replay_is_idempotent():
    bus = FakeEventBus()
    engine = EpisodicEngine()

    engine.clear()

    subscriber = ExperienceEventSubscriber(
        event_bus=bus,
        episodic_engine=engine,
    )

    task_id = uuid4()
    correlation_id = uuid4()

    started = make_event(
        EventType.TASK_STARTED,
        task_id,
        correlation_id,
    )

    step_a = make_step_event(
        EventType.STEP_COMPLETED,
        task_id,
        correlation_id,
        "A",
    )

    step_b = make_step_event(
        EventType.STEP_COMPLETED,
        task_id,
        correlation_id,
        "B",
    )

    step_a_again = make_step_event(
        EventType.STEP_COMPLETED,
        task_id,
        correlation_id,
        "A",
    )

    step_failed = make_step_event(
        EventType.STEP_FAILED,
        task_id,
        correlation_id,
        "C",
    )

    subscriber.handle_event(started)
    subscriber.handle_event(step_a)
    subscriber.handle_event(step_b)
    subscriber.handle_event(step_a_again)
    subscriber.handle_event(step_failed)

    record = engine.store.get_all()[0]

    assert record["actions"] == [
        "A",
        "B",
        "A",
        "C",
    ]

    provenance_events = (
        record["provenance"]["events"]
    )

    provenance_event_ids = [
        item["event_id"]
        for item in provenance_events
    ]

    assert str(step_a.event_id) in provenance_event_ids
    assert str(step_b.event_id) in provenance_event_ids
    assert str(step_a_again.event_id) in provenance_event_ids
    assert str(step_failed.event_id) in provenance_event_ids

    assert len(provenance_event_ids) == 5
    assert len(provenance_event_ids) == len(
        set(provenance_event_ids)
    )

    subscriber.handle_event(step_a)

    record_after_replay = (
        engine.store.get_all()[0]
    )

    assert record_after_replay["actions"] == [
        "A",
        "B",
        "A",
        "C",
    ]

    replay_provenance_ids = [
        item["event_id"]
        for item in record_after_replay[
            "provenance"
        ]["events"]
    ]

    assert replay_provenance_ids.count(
        str(step_a.event_id)
    ) == 1

def test_restart_recovers_open_experience():
    with TemporaryDirectory() as temp:
        path = Path(temp) / "experiences.json"

        first_store = EpisodeStore()
        first_store.path = str(path)
        first_store.episodes = []
        first_store._save()

        first_engine = EpisodicEngine()
        first_engine.store = first_store

        bus = FakeEventBus()

        subscriber = ExperienceEventSubscriber(
            event_bus=bus,
            episodic_engine=first_engine,
        )

        task_id = uuid4()
        correlation_id = uuid4()

        started = make_event(
            EventType.TASK_STARTED,
            task_id,
            correlation_id,
        )

        subscriber.handle_event(started)

        persisted = json.loads(
            path.read_text(
                encoding="utf-8"
            )
        )

        assert len(persisted) == 1

        experience_id = (
            persisted[0]["experience_id"]
        )

        # Simulate a fresh process by constructing
        # a new store/engine over the persisted file.
        second_store = EpisodeStore()
        second_store.path = str(path)
        second_store._load()

        second_engine = EpisodicEngine()
        second_engine.store = second_store

        second_subscriber = (
            ExperienceEventSubscriber(
                event_bus=FakeEventBus(),
                episodic_engine=second_engine,
            )
        )

        completed = make_event(
            EventType.TASK_COMPLETED,
            task_id,
            correlation_id,
        )

        second_subscriber.handle_event(
            completed
        )

        records = (
            second_engine.store.get_all()
        )

        assert len(records) == 1

        record = records[0]

        assert (
            record["experience_id"]
            == experience_id
        )

        assert (
            record["experience_status"]
            == "completed"
        )


def test_different_correlation_creates_distinct_experience():
    bus = FakeEventBus()
    engine = EpisodicEngine()

    engine.clear()

    subscriber = ExperienceEventSubscriber(
        event_bus=bus,
        episodic_engine=engine,
    )

    task_id = uuid4()

    first = make_event(
        EventType.TASK_STARTED,
        task_id,
        uuid4(),
    )

    second = make_event(
        EventType.TASK_STARTED,
        task_id,
        uuid4(),
    )

    subscriber.handle_event(first)
    subscriber.handle_event(second)

    records = engine.store.get_all()

    assert len(records) == 2
    assert (
        records[0]["experience_id"]
        != records[1]["experience_id"]
    )


def test_terminal_without_start_creates_one_experience():
    bus = FakeEventBus()
    engine = EpisodicEngine()

    engine.clear()

    subscriber = ExperienceEventSubscriber(
        event_bus=bus,
        episodic_engine=engine,
    )

    task_id = uuid4()
    correlation_id = uuid4()

    completed = make_event(
        EventType.TASK_COMPLETED,
        task_id,
        correlation_id,
    )

    subscriber.handle_event(completed)
    subscriber.handle_event(completed)

    records = engine.store.get_all()

    # With no START evidence available, the first terminal
    # event creates the fallback experience. Re-delivery of
    # that same event must not create another experience.
    assert len(records) == 1

    record = records[0]

    assert (
        record["experience_status"]
        == "completed"
    )

    assert len(
        record["evidence"]["events"]
    ) == 1
