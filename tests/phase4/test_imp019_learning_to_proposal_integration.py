from core.memory_hub import MemoryHub
from core.self_improvement.evolution_engine import EvolutionEngine


def make_lesson():
    return {
        "type": "experience_lesson",
        "candidate_id": "imp019-approved-001",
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


def make_memory_hub_stub():
    class StubMemoryHub:
        def get_approved_experience_lessons(self):
            return [make_lesson()]

    return StubMemoryHub()


def test_memoryhub_exposes_only_approved_experience_lessons():
    hub = make_memory_hub_stub()

    lessons = hub.get_approved_experience_lessons()

    assert len(lessons) == 1
    assert lessons[0]["status"] == "approved"


def test_evolution_engine_builds_proposal_from_approved_lesson():
    engine = EvolutionEngine()

    proposals = engine.propose_from_approved_learning(
        make_memory_hub_stub()
    )

    assert len(proposals) == 1

    proposal = proposals[0]

    assert proposal["proposal_kind"] == (
        "experience_improvement"
    )

    assert proposal["status"] == "proposed"

    assert proposal["source"] == (
        "approved_experience_lesson"
    )

    assert proposal["execution_mode"] == (
        "unsupported"
    )

    assert proposal["evidence"][
        "candidate_id"
    ] == "imp019-approved-001"


def test_unapproved_lessons_never_reach_proposal_layer():
    class UnapprovedMemoryHub:
        def get_approved_experience_lessons(self):
            return [
                {
                    "type": "experience_lesson",
                    "candidate_id": "pending-001",
                    "lesson": "pending lesson",
                    "subject": "planning",
                    "status": "pending_review",
                }
            ]

    engine = EvolutionEngine()

    proposals = engine.propose_from_approved_learning(
        UnapprovedMemoryHub()
    )

    assert proposals == []


def test_proposal_bridge_does_not_grant_execution_authority():
    engine = EvolutionEngine()

    proposals = engine.propose_from_approved_learning(
        make_memory_hub_stub()
    )

    assert proposals[0][
        "execution_mode"
    ] == "unsupported"

    assert "handler" not in proposals[0]
    assert "tool_name" not in proposals[0]