from tempfile import TemporaryDirectory

from core.self_improvement.evolution_engine import (
    EvolutionEngine,
)

from core.self_improvement.improvement_proposal_store import (
    ImprovementProposalStore,
)


def make_lesson():
    return {
        "type": "experience_lesson",
        "candidate_id": "imp019-persist-001",
        "lesson": (
            "Observed success rate for research "
            "is 75.0% across 4 experiences."
        ),
        "subject": "capability 'research'",
        "supporting_experience_ids": [
            "e1",
            "e2",
            "e3",
            "e4",
        ],
        "sample_size": 4,
        "success_count": 3,
        "failure_count": 1,
        "success_rate": 0.75,
        "confidence_score": 75,
        "status": "approved",
        "source": "episodic_experience",
    }


class ApprovedMemoryHub:

    def get_approved_experience_lessons(self):
        return [make_lesson()]


def test_approved_learning_becomes_persisted_pending_proposal():

    with TemporaryDirectory() as tmpdir:

        store = ImprovementProposalStore(
            f"{tmpdir}/proposals.json"
        )

        engine = EvolutionEngine()

        stored = (
            engine.stage_approved_learning_proposals(
                ApprovedMemoryHub(),
                store,
            )
        )

        assert len(stored) == 1

        proposal = stored[0]

        assert proposal["proposal_id"] == (
            "improvement-imp019-persist-001"
        )

        assert proposal["status"] == (
            "pending_review"
        )

        assert proposal["source"] == (
            "approved_experience_lesson"
        )

        assert proposal["execution_mode"] == (
            "unsupported"
        )

        assert proposal["evidence"][
            "candidate_id"
        ] == "imp019-persist-001"

        reloaded = ImprovementProposalStore(
            f"{tmpdir}/proposals.json"
        )

        pending = reloaded.list_pending()

        assert len(pending) == 1

        assert pending[0][
            "proposal_id"
        ] == "improvement-imp019-persist-001"


def test_persisted_proposal_does_not_execute():

    with TemporaryDirectory() as tmpdir:

        store = ImprovementProposalStore(
            f"{tmpdir}/proposals.json"
        )

        engine = EvolutionEngine()

        stored = (
            engine.stage_approved_learning_proposals(
                ApprovedMemoryHub(),
                store,
            )
        )

        proposal = stored[0]

        assert proposal[
            "execution_mode"
        ] == "unsupported"

        assert proposal[
            "status"
        ] == "pending_review"

        assert "handler" not in proposal
        assert "execute" not in proposal
        assert "tool_name" not in proposal


def test_duplicate_generation_is_idempotent():

    with TemporaryDirectory() as tmpdir:

        store = ImprovementProposalStore(
            f"{tmpdir}/proposals.json"
        )

        engine = EvolutionEngine()
        memory = ApprovedMemoryHub()

        first = (
            engine.stage_approved_learning_proposals(
                memory,
                store,
            )
        )

        second = (
            engine.stage_approved_learning_proposals(
                memory,
                store,
            )
        )

        assert len(first) == 1
        assert len(second) == 1

        assert store.count() == {
            "pending": 1,
            "approved": 0,
            "rejected": 0,
            "total": 1,
        }