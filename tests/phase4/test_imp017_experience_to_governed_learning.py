from tempfile import TemporaryDirectory

from core.episodic.episode_store import EpisodeStore
from core.episodic.episodic_engine import EpisodicEngine


class FakeMemoryHub:

    def __init__(self):
        self.staged = []
        self.approved = False

    def stage_learning(self, item):
        staged = dict(item)
        staged["status"] = "pending_review"
        self.staged.append(staged)
        return True


def make_engine():
    temp = TemporaryDirectory()

    store = EpisodeStore()
    store.path = f"{temp.name}/experiences.json"
    store.episodes = []
    store._save()

    engine = EpisodicEngine()
    engine.store = store

    return engine, temp


def test_experience_to_governed_learning():
    engine, temp = make_engine()

    try:
        for index in range(3):
            engine.remember(
                title=f"Research success {index}",
                description="Successful research",
                capability="research",
                tool_id="browser_agent",
                concepts=["memory"],
                outcome="completed",
                experience_status="completed",
            )

        engine.remember(
            title="Research failure",
            description="Failed research",
            capability="research",
            tool_id="browser_agent",
            concepts=["memory"],
            outcome="failed",
            experience_status="failed",
        )

        query = engine.query_experiences()

        assert len(
            query.by_capability("research")
        ) == 4

        candidate = (
            engine.synthesize_lesson_candidate(
                capability="research"
            )
        )

        assert candidate is not None
        assert candidate["sample_size"] == 4
        assert candidate["success_count"] == 3
        assert candidate["failure_count"] == 1
        assert candidate["success_rate"] == 0.75

        hub = FakeMemoryHub()

        staged = (
            engine.stage_lesson_candidate(
                candidate,
                hub,
            )
        )

        assert len(hub.staged) == 1

        pending = hub.staged[0]

        assert pending["status"] == (
            "pending_review"
        )

        assert pending["source"] == (
            "episodic_experience"
        )

        assert pending["confidence_score"] == 75

        assert pending[
            "supporting_experience_ids"
        ]

        assert len(
            pending[
                "supporting_experience_ids"
            ]
        ) == 4

        # The governed adapter must not promote automatically.
        assert hub.approved is False

    finally:
        temp.cleanup()


def test_insufficient_evidence_never_reaches_staging():
    engine, temp = make_engine()

    try:
        engine.remember(
            title="Only observation",
            description="Single result",
            capability="research",
            tool_id="browser_agent",
            outcome="completed",
            experience_status="completed",
        )

        candidate = (
            engine.synthesize_lesson_candidate(
                capability="research"
            )
        )

        assert candidate is None

        hub = FakeMemoryHub()

        if candidate is not None:
            engine.stage_lesson_candidate(
                candidate,
                hub,
            )

        assert hub.staged == []

    finally:
        temp.cleanup()