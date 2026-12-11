from types import SimpleNamespace

from core.agent_loop import AgentLoop
from core.planning.planning_engine import Plan, PlanStep


def _make_loop():
    loop = AgentLoop.__new__(AgentLoop)

    loop._active_lesson_records = []
    loop._active_selected_artifact_ids = []

    return loop


def _lesson_record(artifact_id, lesson):
    return {
        "type": "experience_lesson",
        "lesson": lesson,
        "confidence": 0.9,
        "learning_artifact": {
            "artifact_id": artifact_id,
            "strategy": lesson,
        },
    }


def test_gate_c1_planner_context_preserves_artifact_identity():
    """
    Planner-facing context must preserve canonical artifact identity
    independently from the human-readable lesson.
    """
    loop = _make_loop()

    records = [
        _lesson_record(
            "artifact:alpha",
            "Prefer the existing indexed source.",
        ),
        _lesson_record(
            "artifact:beta",
            "Validate important results independently.",
        ),
    ]

    loop._active_lesson_records = records

    context = loop._build_lesson_planning_context(records)

    assert context[0]["lesson"] == (
        "Prefer the existing indexed source."
    )
    assert context[0]["artifact_id"] == "artifact:alpha"

    assert context[1]["lesson"] == (
        "Validate important results independently."
    )
    assert context[1]["artifact_id"] == "artifact:beta"


def test_gate_c1_legacy_lesson_without_artifact_is_preserved():
    """
    Legacy experience lessons remain usable but carry no fabricated
    canonical artifact identity.
    """
    loop = _make_loop()

    records = [
        {
            "type": "experience_lesson",
            "lesson": "Use the existing workflow.",
            "confidence": 0.9,
        }
    ]

    context = loop._build_lesson_planning_context(records)

    assert context == [
        {
            "lesson": "Use the existing workflow.",
            "artifact_id": None,
        }
    ]


def test_gate_c1_duplicate_artifacts_are_deduplicated():
    """
    The same artifact must appear only once in planner identity context.
    """
    loop = _make_loop()

    records = [
        _lesson_record(
            "artifact:alpha",
            "Prefer the indexed source.",
        ),
        _lesson_record(
            "artifact:alpha",
            "Prefer the indexed source.",
        ),
    ]

    context = loop._build_lesson_planning_context(records)

    assert context == [
        {
            "lesson": "Prefer the indexed source.",
            "artifact_id": "artifact:alpha",
        }
    ]


def test_gate_c1_empty_records_return_empty_context():
    loop = _make_loop()

    assert loop._build_lesson_planning_context([]) == []


def test_gate_c1_plan_step_metadata_can_carry_artifact_identity():
    """
    The existing canonical PlanStep.metadata field is the intended
    identity carrier. No new PlanStep field is required.
    """
    step = PlanStep(
        step_id="step:1",
        task="Use the existing indexed source.",
        original_query="Find the relevant information.",
        capability="research",
        metadata={
            "learning_artifact_id": "artifact:alpha",
        },
    )

    assert step.metadata["learning_artifact_id"] == "artifact:alpha"


def test_gate_c1_plan_preserves_identity_across_canonical_boundary():
    """
    A canonical Plan must retain the artifact identity carried by
    PlanStep.metadata.
    """
    step = PlanStep(
        step_id="step:1",
        task="Use the existing indexed source.",
        original_query="Find the relevant information.",
        capability="research",
        metadata={
            "learning_artifact_id": "artifact:alpha",
        },
    )

    plan = Plan(
        plan_id="plan:test",
        goal="Find the relevant information.",
        steps=(step,),
    )

    assert plan.steps[0].metadata["learning_artifact_id"] == (
        "artifact:alpha"
    )


def test_gate_c1_retrieval_does_not_create_selection():
    """
    C-1 must never convert retrieval into selection.
    """
    loop = _make_loop()

    records = [
        _lesson_record(
            "artifact:alpha",
            "Prefer the indexed source.",
        )
    ]

    loop._active_lesson_records = records

    loop._build_lesson_planning_context(records)

    assert loop._active_selected_artifact_ids == []


def test_gate_c1_identity_context_does_not_mutate_artifact():
    """
    Building planner identity context must be observational only.
    """
    loop = _make_loop()

    record = _lesson_record(
        "artifact:alpha",
        "Prefer the indexed source.",
    )

    artifact = record["learning_artifact"]

    artifact["retrieval_count"] = 4
    artifact["application_count"] = 1
    artifact["success_count"] = 1
    artifact["failure_count"] = 0
    artifact["utility"] = 1.0

    before = dict(artifact)

    loop._build_lesson_planning_context([record])

    assert artifact == before
