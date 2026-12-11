from pathlib import Path
from tempfile import TemporaryDirectory

from core.memory_hub import MemoryHub


def test_runtime_recall_probe():

    with TemporaryDirectory() as tmpdir:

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

        item = {
            "type": "experience_lesson",
            "candidate_id": "imp018-runtime",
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

        hub.stage_learning(item)

        hub.approve_learning(
            min_confidence=70
        )

        stored = hub._knowledge._entries[0]

        print("")
        print("STORED:", stored)
        print("")
        print(
            "DIRECT RECALL:",
            repr(
                hub._knowledge.recall(
                    "research"
                )
            )
        )
        print("")
        print(
            "PUBLIC RECALL:",
            repr(
                hub.recall(
                    "research"
                )
            )
        )

        assert stored["lesson"]
        assert stored["confidence"] == 0.75

        # This reveals whether the implementation can
        # tokenize the exact stored lesson.
        import re

        query_tokens = set(
            re.findall(
                r"[a-z0-9_]+",
                "research".lower(),
            )
        )

        lesson_tokens = set(
            re.findall(
                r"[a-z0-9_]+",
                stored["lesson"].lower(),
            )
        )

        print("")
        print(
            "QUERY TOKENS:",
            query_tokens,
        )
        print(
            "LESSON TOKENS:",
            lesson_tokens,
        )
        print(
            "INTERSECTION:",
            query_tokens & lesson_tokens,
        )

        assert "research" in lesson_tokens


if __name__ == "__main__":
    test_runtime_recall_probe()