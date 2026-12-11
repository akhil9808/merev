from core.episodic.episodic_engine import EpisodicEngine


class FakeMemoryHub:

    def __init__(self):
        self.staged = []

    def stage_learning(self, item):
        staged = dict(item)
        staged["status"] = "pending_review"
        self.staged.append(staged)
        return True


def make_candidate():
    return {
        "candidate_id": "lesson-candidate-test-001",
        "kind": "experience_lesson",
        "claim": (
            "Observed research success rate is "
            "75.0% across 4 experiences."
        ),
        "subject": "capability 'research'",
        "supporting_experience_ids": [
            "e1",
            "e2",
            "e3",
            "e4",
        ],
        "success_count": 3,
        "failure_count": 1,
        "sample_size": 4,
        "success_rate": 0.75,
        "confidence": 0.75,
        "status": "candidate",
    }


def test_lesson_candidate_stages_for_review():
    engine = EpisodicEngine()
    hub = FakeMemoryHub()

    staged = engine.stage_lesson_candidate(
        make_candidate(),
        hub,
    )

    assert len(hub.staged) == 1

    item = hub.staged[0]

    assert staged["candidate_id"] == (
        "lesson-candidate-test-001"
    )

    assert item["status"] == (
        "pending_review"
    )

    assert item["type"] == (
        "experience_lesson"
    )

    assert item["source"] == (
        "episodic_experience"
    )

    assert item["confidence"] == 0.75
    assert item["confidence_score"] == 75

    assert item[
        "supporting_experience_ids"
    ] == [
        "e1",
        "e2",
        "e3",
        "e4",
    ]


def test_staging_does_not_approve():
    engine = EpisodicEngine()
    hub = FakeMemoryHub()

    engine.stage_lesson_candidate(
        make_candidate(),
        hub,
    )

    assert hub.staged[0]["status"] == (
        "pending_review"
    )

    assert not hasattr(
        hub,
        "approve_learning",
    )


def test_invalid_candidate_is_rejected():
    engine = EpisodicEngine()
    hub = FakeMemoryHub()

    try:
        engine.stage_lesson_candidate(
            {
                "claim": "invalid"
            },
            hub,
        )
    except ValueError:
        pass
    else:
        raise AssertionError(
            "candidate without candidate_id "
            "must be rejected"
        )


def test_invalid_memory_gateway_is_rejected():
    engine = EpisodicEngine()

    try:
        engine.stage_lesson_candidate(
            make_candidate(),
            object(),
        )
    except TypeError:
        pass
    else:
        raise AssertionError(
            "invalid memory gateway must "
            "be rejected"
        )