from __future__ import annotations

from tempfile import TemporaryDirectory
from uuid import uuid4

from core.episodic.episode_store import EpisodeStore
from core.episodic.episodic_engine import EpisodicEngine
from core.memory_hub import MemoryHub
from core.events.experience_subscriber import ExperienceEventSubscriber
from core.events.schemas import Event, EventType
from core.reflection.reflection_engine import (
    FailureAnalysis,
    QualityScore,
    ReflectionRecord,
)


class FakeEventBus:
    def subscribe(self, topic, listener):
        return True

    def unsubscribe(self, topic, listener):
        return True


def make_event(
    event_type,
    task_id,
    correlation_id,
    payload=None,
):
    return Event(
        event_id=uuid4(),
        event_type=event_type,
        timestamp=100.0,
        task_id=task_id,
        session_id=uuid4(),
        producer="imp017.local.test",
        payload=payload or {},
        metadata={},
        correlation_id=correlation_id,
        causation_id=uuid4(),
    )


def make_engine():
    temp = TemporaryDirectory()

    store = EpisodeStore()
    store.path = f"{temp.name}/experiences.json"
    store.episodes = []
    store._save()

    engine = EpisodicEngine()
    engine.store = store

    return engine, temp


def test_completed_experience_accepts_reflection():
    engine, temp = make_engine()

    try:
        task_id = uuid4()
        correlation_id = uuid4()

        subscriber = ExperienceEventSubscriber(
            FakeEventBus(),
            engine,
            MemoryHub(),
        )

        subscriber.handle_event(
            make_event(
                EventType.TASK_STARTED,
                task_id,
                correlation_id,
                {
                    "task_name": "IMP-017 reflection test",
                },
            )
        )

        subscriber.handle_event(
            make_event(
                EventType.TASK_COMPLETED,
                task_id,
                correlation_id,
                {
                    "status": "completed",
                },
            )
        )

        reflection = ReflectionRecord(
            trace_id="imp017-trace-001",
            quality_score=QualityScore(
                overall_score=0.91,
                confidence_score=0.88,
                usefulness_score=0.94,
                efficiency_score=0.87,
                schema_compliance_score=1.0,
            ),
            failure_analysis=None,
            goal_satisfied=True,
            confidence_verified=True,
            observations=(
                "reflection persisted",
                "experience remained identifiable",
            ),
            capability_type="research",
            tool_id="research_worker",
        )

        subscriber.handle_event(
            make_event(
                EventType.REFLECTION_COMPLETED,
                task_id,
                correlation_id,
                {
                    "reflection": reflection,
                },
            )
        )

        records = engine.store.get_all()

        assert len(records) == 1

        record = records[0]

        assert record["experience_status"] == "completed"

        assert record["reflection"]["trace_id"] == (
            "imp017-trace-001"
        )

        assert record["quality"]["overall_score"] == 0.91

        assert record["learned"]["observations"] == [
            "reflection persisted",
            "experience remained identifiable",
        ]

        assert len(record["evidence"]["events"]) == 3

        reloaded = EpisodeStore()
        reloaded.path = engine.store.path
        reloaded._load()

        restored = reloaded.get_all()[0]

        assert restored["reflection"]["trace_id"] == (
            "imp017-trace-001"
        )
        assert restored["quality"]["overall_score"] == 0.91

    finally:
        temp.cleanup()


def test_reflection_event_is_idempotent():
    engine, temp = make_engine()

    try:
        task_id = uuid4()
        correlation_id = uuid4()

        subscriber = ExperienceEventSubscriber(
            FakeEventBus(),
            engine,
            MemoryHub(),
        )

        subscriber.handle_event(
            make_event(
                EventType.TASK_STARTED,
                task_id,
                correlation_id,
            )
        )

        reflection = ReflectionRecord(
            trace_id="imp017-trace-idempotent",
            quality_score=QualityScore(
                0.70,
                0.70,
                0.70,
                0.70,
                0.70,
            ),
            failure_analysis=None,
            goal_satisfied=True,
            confidence_verified=True,
            observations=(),
        )

        event = make_event(
            EventType.REFLECTION_COMPLETED,
            task_id,
            correlation_id,
            {
                "reflection": reflection,
            },
        )

        subscriber.handle_event(event)
        subscriber.handle_event(event)

        record = engine.store.get_all()[0]

        assert len(record["evidence"]["events"]) == 2

        assert record["reflection"]["trace_id"] == (
            "imp017-trace-idempotent"
        )

    finally:
        temp.cleanup()


def test_failed_experience_accepts_failure_reflection():
    engine, temp = make_engine()

    try:
        task_id = uuid4()
        correlation_id = uuid4()

        subscriber = ExperienceEventSubscriber(
            FakeEventBus(),
            engine,
            MemoryHub(),
        )

        subscriber.handle_event(
            make_event(
                EventType.TASK_STARTED,
                task_id,
                correlation_id,
            )
        )

        subscriber.handle_event(
            make_event(
                EventType.TASK_FAILED,
                task_id,
                correlation_id,
                {
                    "status": "failed",
                    "error_message": "deterministic failure",
                },
            )
        )

        failure = FailureAnalysis(
            error_code="IMP017_TEST_FAILURE",
            pipeline_stage="execution",
            root_cause="test",
            recoverable=True,
        )

        reflection = ReflectionRecord(
            trace_id="imp017-trace-failure",
            quality_score=QualityScore(
                0.20,
                0.90,
                0.10,
                0.20,
                1.00,
            ),
            failure_analysis=failure,
            goal_satisfied=False,
            confidence_verified=True,
            observations=(
                "failure correctly classified",
            ),
        )

        subscriber.handle_event(
            make_event(
                EventType.REFLECTION_COMPLETED,
                task_id,
                correlation_id,
                {
                    "reflection": reflection,
                },
            )
        )

        record = engine.store.get_all()[0]

        assert record["experience_status"] == "failed"
        assert record["reflection"]["trace_id"] == (
            "imp017-trace-failure"
        )
        assert (
            record["learned"]["failure_analysis"]["pipeline_stage"]
            == "execution"
        )

    finally:
        temp.cleanup()


def test_reflection_without_matching_experience_is_safe_noop():
    engine, temp = make_engine()

    try:
        task_id = uuid4()
        correlation_id = uuid4()

        subscriber = ExperienceEventSubscriber(
            FakeEventBus(),
            engine,
            MemoryHub(),
        )

        reflection = ReflectionRecord(
            trace_id="imp017-trace-orphan",
            quality_score=QualityScore(
                0.50,
                0.50,
                0.50,
                0.50,
                0.50,
            ),
            failure_analysis=None,
            goal_satisfied=False,
            confidence_verified=True,
            observations=(),
        )

        subscriber.handle_event(
            make_event(
                EventType.REFLECTION_COMPLETED,
                task_id,
                correlation_id,
                {
                    "reflection": reflection,
                },
            )
        )

        assert engine.store.get_all() == []

    finally:
        temp.cleanup()

