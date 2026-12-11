from pathlib import Path
from tempfile import TemporaryDirectory

from core.memory_hub import MemoryHub


def make_hub(tmpdir):
    hub = MemoryHub()

    hub._knowledge.path = str(
        Path(tmpdir) / "knowledge.json"
    )

    hub._knowledge._entries = []
    hub._knowledge._hashes = set()

    hub.pending_learning_path = str(
        Path(tmpdir) / "pending_learning.json"
    )

    hub.pending_learning = []

    return hub


def make_candidate(confidence_score=75):
    return {
        "type": "experience_lesson",
        "candidate_id": "imp018-lesson-001",
        "lesson": (
            "Observed success rate for capability "
            "'research' is 75.0% across 4 experiences."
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
        "confidence": confidence_score / 100,
        "confidence_score": confidence_score,
        "source": "episodic_experience",
        "status": "candidate",
    }


def test_approved_experience_lesson_is_persisted_and_retrievable():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        hub.stage_learning(
            make_candidate(75)
        )

        hub.approve_learning(
            min_confidence=70
        )

        assert hub.pending_learning == []

        assert len(
            hub._knowledge._entries
        ) == 1

        stored = hub._knowledge._entries[0]

        assert stored["status"] == "approved"
        assert stored["type"] == "experience_lesson"
        assert stored["candidate_id"] == (
            "imp018-lesson-001"
        )

        recalled = hub.recall(
            "research"
        )

        assert recalled
        assert "imp018-lesson-001" in recalled


def test_low_confidence_experience_lesson_remains_rejected():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        hub.stage_learning(
            make_candidate(69)
        )

        hub.approve_learning(
            min_confidence=70
        )

        assert len(
            hub.pending_learning
        ) == 1

        assert (
            hub.pending_learning[0]["status"]
            == "rejected"
        )

        assert (
            hub._knowledge._entries == []
        )


def test_recall_matches_punctuation_normalized_terms():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        hub.stage_learning(
            make_candidate(75)
        )

        hub.approve_learning(
            min_confidence=70
        )

        assert hub.recall(
            "research"
        )

        assert hub.recall(
            "75%"
        )

        assert hub.recall(
            "4 experiences"
        )