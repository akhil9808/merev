from tempfile import TemporaryDirectory

from core.episodic.episode_store import EpisodeStore
from core.episodic.episodic_engine import EpisodicEngine


def make_engine():
    temp = TemporaryDirectory()

    store = EpisodeStore()
    store.path = f"{temp.name}/experiences.json"
    store.episodes = []
    store._save()

    engine = EpisodicEngine()
    engine.store = store

    return engine, temp


def seed_research_experiences(engine):
    engine.remember(
        title="Research 1",
        description="Successful repository research",
        capability="research",
        tool_id="browser_agent",
        concepts=["memory"],
        outcome="completed",
        experience_status="completed",
    )

    engine.remember(
        title="Research 2",
        description="Successful repository research",
        capability="research",
        tool_id="browser_agent",
        concepts=["memory"],
        outcome="completed",
        experience_status="completed",
    )

    engine.remember(
        title="Research 3",
        description="Successful repository research",
        capability="research",
        tool_id="browser_agent",
        concepts=["memory"],
        outcome="completed",
        experience_status="completed",
    )

    engine.remember(
        title="Research 4",
        description="Failed repository research",
        capability="research",
        tool_id="browser_agent",
        concepts=["memory"],
        outcome="failed",
        experience_status="failed",
    )


def test_engine_synthesizes_lesson_candidate():
    engine, temp = make_engine()

    try:
        seed_research_experiences(
            engine
        )

        candidate = (
            engine.synthesize_lesson_candidate(
                capability="research",
            )
        )

        assert candidate is not None

        assert candidate["kind"] == (
            "experience_lesson"
        )

        assert candidate["status"] == (
            "candidate"
        )

        assert candidate["sample_size"] == 4
        assert candidate["success_count"] == 3
        assert candidate["failure_count"] == 1
        assert candidate["success_rate"] == 0.75
        assert candidate["confidence"] == 0.75

        assert set(
            candidate[
                "supporting_experience_ids"
            ]
        ) == {
            item["experience_id"]
            for item in engine.query_experiences().all()
        }

    finally:
        temp.cleanup()


def test_engine_can_override_minimum_sample_size():
    engine, temp = make_engine()

    try:
        engine.remember(
            title="Single success",
            description="One observed result",
            capability="research",
            tool_id="browser_agent",
            outcome="completed",
            experience_status="completed",
        )

        candidate = (
            engine.synthesize_lesson_candidate(
                capability="research",
                min_samples=1,
            )
        )

        assert candidate is not None
        assert candidate["sample_size"] == 1
        assert candidate["success_count"] == 1
        assert candidate["failure_count"] == 0
        assert candidate["success_rate"] == 1.0
        assert candidate["confidence"] == 1.0

    finally:
        temp.cleanup()