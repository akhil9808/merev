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


def test_episodic_engine_exposes_experience_query():
    engine, temp = make_engine()

    try:
        engine.remember(
            title="Successful research",
            description="Repository research completed",
            concepts=["research", "memory"],
            outcome="completed",
            experience_status="completed",
        )

        engine.remember(
            title="Failed research",
            description="Provider failed",
            concepts=["research", "provider"],
            outcome="failed",
            experience_status="failed",
        )

        query = engine.query_experiences()

        assert len(query.all()) == 2
        assert len(query.successful()) == 1
        assert len(query.failed()) == 1

        assert query.search("memory")[0]["title"] == (
            "Successful research"
        )

        assert engine.experience_summary() == {
            "total": 2,
            "successful": 1,
            "failed": 1,
            "reflected": 0,
        }

    finally:
        temp.cleanup()


def test_episodic_engine_query_reflected_experiences():
    engine, temp = make_engine()

    try:
        engine.remember(
            title="Reflected task",
            description="Task with reflection",
            concepts=["reflection"],
            outcome="completed",
            experience_status="completed",
            reflection={
                "trace_id": "integration-test",
            },
        )

        query = engine.query_experiences()

        assert len(query.reflected()) == 1

        assert (
            query.reflected()[0]
            ["reflection"]
            ["trace_id"]
            == "integration-test"
        )

        assert engine.experience_summary() == {
            "total": 1,
            "successful": 1,
            "failed": 0,
            "reflected": 1,
        }

    finally:
        temp.cleanup()