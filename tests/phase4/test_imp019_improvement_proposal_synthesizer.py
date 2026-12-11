from core.self_improvement.improvement_proposal_synthesizer import (
    ImprovementProposalSynthesizer,
)


def make_lesson(**overrides):
    lesson = {
        "type": "experience_lesson",
        "candidate_id": "lesson-candidate-001",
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
        "sample_size": 4,
        "success_count": 3,
        "failure_count": 1,
        "success_rate": 0.75,
        "confidence_score": 75,
        "status": "approved",
    }

    lesson.update(overrides)
    return lesson


def test_approved_lesson_becomes_unsupported_proposal():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [make_lesson()]
    )

    assert len(proposals) == 1

    proposal = proposals[0]

    assert proposal["proposal_kind"] == (
        "experience_improvement"
    )

    assert proposal["status"] == (
        "proposed"
    )

    assert proposal["source"] == (
        "approved_experience_lesson"
    )

    assert proposal["execution_mode"] == (
        "unsupported"
    )

    assert proposal["target_system"] == (
        "general_system"
    )

    assert proposal["evidence"][
        "candidate_id"
    ] == "lesson-candidate-001"

    assert proposal["evidence"][
        "supporting_experience_ids"
    ] == [
        "e1",
        "e2",
        "e3",
        "e4",
    ]


def test_unapproved_lesson_is_ignored():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [
            make_lesson(
                status="pending_review"
            )
        ]
    )

    assert proposals == []


def test_non_experience_knowledge_is_ignored():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [
            {
                "status": "approved",
                "type": "document",
                "lesson": "not an experience lesson",
            }
        ]
    )

    assert proposals == []


def test_missing_candidate_id_is_ignored():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [
            make_lesson(
                candidate_id=""
            )
        ]
    )

    assert proposals == []


def test_memory_subject_maps_to_memory_system():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [
            make_lesson(
                subject="memory system"
            )
        ]
    )

    assert proposals[0][
        "target_system"
    ] == "memory_system"


def test_proposal_never_receives_execution_authority():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [
            make_lesson()
        ]
    )

    assert proposals[0][
        "execution_mode"
    ] == "unsupported"

    assert "handler" not in proposals[0]

    assert "tool_name" not in proposals[0]


def test_evidence_is_preserved():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [
            make_lesson()
        ]
    )

    evidence = proposals[0]["evidence"]

    assert evidence["sample_size"] == 4
    assert evidence["success_count"] == 3
    assert evidence["failure_count"] == 1
    assert evidence["success_rate"] == 0.75
    assert evidence["confidence_score"] == 75


def test_multiple_approved_lessons_generate_multiple_proposals():
    synthesizer = (
        ImprovementProposalSynthesizer()
    )

    proposals = synthesizer.synthesize(
        [
            make_lesson(
                candidate_id="lesson-a"
            ),
            make_lesson(
                candidate_id="lesson-b",
                subject="planning system",
            ),
        ]
    )

    assert len(proposals) == 2

    assert {
        item["evidence"]["candidate_id"]
        for item in proposals
    } == {
        "lesson-a",
        "lesson-b",
    }