from pathlib import Path

from core.memory.stores.knowledge_store import (
    KnowledgeStore,
)


def test_valid_experience_lesson_is_stored_by_current_knowledge_store():

    root = Path(__file__).resolve().parents[2]

    probe_path = (
        root
        / "data"
        / "imp018_probe_knowledge.json"
    )

    if probe_path.exists():
        probe_path.unlink()

    try:
        store = KnowledgeStore(
            str(probe_path)
        )

        candidate = {
            "type": "experience_lesson",
            "candidate_id": "imp018-probe",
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
            "confidence": 0.75,
            "confidence_score": 75,
            "source": "episodic_experience",
            "status": "pending_review",
        }

        before = len(
            store._entries
        )

        stored = store.add(
            candidate
        )

        after = len(
            store._entries
        )

        print(
            "Entries before:",
            before,
        )

        print(
            "Entries after :",
            after,
        )

        assert stored is True
        assert after == before + 1

        print(
            "PASS: valid experience lesson is stored by "
            "KnowledgeStore."
        )

    finally:
        if probe_path.exists():
            probe_path.unlink()