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


def make_candidate(
    *,
    confidence_score=75,
    candidate_id="imp018-lesson-001",
):
    return {
        "type": "experience_lesson",
        "candidate_id": candidate_id,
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


def test_approved_experience_lesson_becomes_retrievable_knowledge():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        hub.stage_learning(
            make_candidate()
        )

        assert (
            hub.pending_learning[0]["status"]
            == "pending_review"
        )

        hub.approve_learning(
            min_confidence=70
        )

        assert hub.pending_learning == []
        assert len(hub._knowledge._entries) == 1

        stored = hub._knowledge._entries[0]

        assert stored["status"] == "approved"
        assert stored["type"] == "experience_lesson"
        assert stored["candidate_id"] == (
            "imp018-lesson-001"
        )

        assert stored["supporting_experience_ids"] == [
            "e1",
            "e2",
            "e3",
            "e4",
        ]

        assert stored["source"] == (
            "episodic_experience"
        )

        recalled = hub.recall("research")

        assert recalled
        assert "imp018-lesson-001" in recalled


def test_low_confidence_experience_lesson_is_not_promoted():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        hub.stage_learning(
            make_candidate(
                confidence_score=69,
                candidate_id="imp018-low-confidence",
            )
        )

        hub.approve_learning(
            min_confidence=70
        )

        assert len(hub.pending_learning) == 1

        assert (
            hub.pending_learning[0]["status"]
            == "rejected"
        )

        assert hub._knowledge._entries == []


def test_recall_normalizes_punctuation():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        hub.stage_learning(
            make_candidate()
        )

        hub.approve_learning(
            min_confidence=70
        )

        assert hub.recall("research")
        assert hub.recall("75%")
        assert hub.recall("4 experiences")


def test_stage_learning_never_auto_approves():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        candidate = make_candidate()
        candidate["status"] = "approved"

        hub.stage_learning(candidate)

        assert len(hub.pending_learning) == 1

        assert (
            hub.pending_learning[0]["status"]
            == "pending_review"
        )

        assert hub._knowledge._entries == []


def test_direct_memoryhub_knowledge_api_is_public():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        # add_knowledge is part of the frozen MemoryHub public API.
        assert hasattr(
            hub,
            "add_knowledge",
        )

def test_experience_lesson_requires_sufficient_evidence():
    with TemporaryDirectory() as tmpdir:

        hub = make_hub(tmpdir)

        insufficient = make_candidate()

        insufficient["sample_size"] = 2
        insufficient["success_count"] = 2
        insufficient["failure_count"] = 0
        insufficient[
            "supporting_experience_ids"
        ] = ["e1", "e2"]

        hub.stage_learning(
            insufficient
        )

        hub.approve_learning(
            min_confidence=70
        )

        assert hub._knowledge._entries == []

        assert len(
            hub.pending_learning
        ) == 1

        assert (
            hub.pending_learning[0]["status"]
            == "rejected"
        )
