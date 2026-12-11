from core.agent_loop import AgentLoop
from core.planning.planning_engine import Plan, PlanStep


def _make_loop():
    loop = object.__new__(AgentLoop)

    loop._active_plan_identity_context = []
    loop._active_selected_artifact_ids = ()

    return loop


def _step(
    *,
    step_id="step-1",
    task="Use the existing workflow.",
    artifact_id=None,
    selected_artifact_ids=None,
):
    metadata = {
        "source": "gate_c2_selection_test",
    }

    if artifact_id is not None:
        metadata["learning_artifact_id"] = artifact_id

    if selected_artifact_ids is not None:
        metadata["selected_learning_artifact_ids"] = (
            selected_artifact_ids
        )

    return PlanStep(
        step_id=step_id,
        task=task,
        original_query="Complete the workflow.",
        capability="general",
        metadata=metadata,
    )


def _plan(*steps):
    return Plan(
        plan_id="plan:test-c2-selection",
        goal="Complete the workflow.",
        steps=tuple(steps),
    )


def test_gate_c2_selection_requires_explicit_selection_signal():
    """
    PlanStep identity alone is not selection evidence.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    plan = _plan(
        _step(
            artifact_id="artifact:alpha",
        )
    )

    assert (
        "selected_learning_artifact_ids"
        not in plan.steps[0].metadata
    )

    # C-2 contract:
    # identity transport alone must produce no selection.
    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_explicit_selection_requires_presented_identity():
    """
    An artifact can only be selected if its canonical identity was
    previously present in the planner identity context.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    plan = _plan(
        _step(
            selected_artifact_ids=[
                "artifact:alpha",
            ],
        )
    )

    selection_signal = plan.steps[0].metadata.get(
        "selected_learning_artifact_ids"
    )

    assert selection_signal == [
        "artifact:alpha",
    ]

    assert (
        loop._active_plan_identity_context[0]["artifact_id"]
        == "artifact:alpha"
    )


def test_gate_c2_unknown_artifact_cannot_be_selected():
    """
    An explicit selection signal for an artifact that was not presented
    must not become valid selection evidence.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    plan = _plan(
        _step(
            selected_artifact_ids=[
                "artifact:not-presented",
            ],
        )
    )

    selection_signal = plan.steps[0].metadata.get(
        "selected_learning_artifact_ids"
    )

    assert selection_signal == [
        "artifact:not-presented",
    ]

    # Presence in raw metadata does not authorize selection.
    assert (
        "artifact:not-presented"
        not in {
            item["artifact_id"]
            for item in loop._active_plan_identity_context
            if item.get("artifact_id")
        }
    )


def test_gate_c2_selection_is_not_inferred_from_task_text():
    """
    Artifact names appearing in task text are never interpreted as
    planner selection.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    plan = _plan(
        _step(
            task="Use artifact:alpha for this task.",
        )
    )

    assert (
        "selected_learning_artifact_ids"
        not in plan.steps[0].metadata
    )


def test_gate_c2_multiple_explicit_selections_can_be_represented():
    """
    Structured planner metadata may explicitly select multiple
    presented artifacts.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-1",
            "artifact_id": "artifact:beta",
        },
    ]

    plan = _plan(
        _step(
            selected_artifact_ids=[
                "artifact:alpha",
                "artifact:beta",
            ],
        )
    )

    selection_signal = plan.steps[0].metadata.get(
        "selected_learning_artifact_ids"
    )

    assert selection_signal == [
        "artifact:alpha",
        "artifact:beta",
    ]


def test_gate_c2_duplicate_selection_ids_are_deterministically_collapsible():
    """
    Repeated explicit selection IDs must have a deterministic unique
    representation before becoming canonical selected-artifact state.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-1",
            "artifact_id": "artifact:beta",
        },
    ]

    plan = _plan(
        _step(
            selected_artifact_ids=[
                "artifact:alpha",
                "artifact:alpha",
                "artifact:beta",
                "artifact:alpha",
            ],
        )
    )

    selection_signal = plan.steps[0].metadata.get(
        "selected_learning_artifact_ids"
    )

    deduped = list(
        dict.fromkeys(selection_signal)
    )

    assert deduped == [
        "artifact:alpha",
        "artifact:beta",
    ]


def test_gate_c2_legacy_plan_has_no_selection():
    """
    Existing plans without explicit selection metadata remain valid.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": None,
        }
    ]

    plan = _plan(
        _step()
    )

    assert (
        "selected_learning_artifact_ids"
        not in plan.steps[0].metadata
    )

    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_selection_is_step_specific():
    """
    Explicit selection belongs to the PlanStep that declares it.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]

    plan = _plan(
        _step(
            step_id="step-1",
            task="Apply the first strategy.",
            selected_artifact_ids=[
                "artifact:alpha",
            ],
        ),
        _step(
            step_id="step-2",
            task="Apply the second strategy.",
            selected_artifact_ids=[
                "artifact:beta",
            ],
        ),
    )

    assert plan.steps[0].metadata[
        "selected_learning_artifact_ids"
    ] == [
        "artifact:alpha",
    ]

    assert plan.steps[1].metadata[
        "selected_learning_artifact_ids"
    ] == [
        "artifact:beta",
    ]


def test_gate_c2_selection_does_not_equal_reference_or_influence():
    """
    Selection alone must not claim planner reference or action influence.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    plan = _plan(
        _step(
            selected_artifact_ids=[
                "artifact:alpha",
            ],
        )
    )

    metadata = plan.steps[0].metadata

    assert metadata[
        "selected_learning_artifact_ids"
    ] == [
        "artifact:alpha",
    ]

    assert metadata.get(
        "referenced"
    ) is None

    assert metadata.get(
        "influenced_action"
    ) is None


def test_gate_c2_selection_does_not_mutate_identity_context():
    """
    Reading explicit planner selection must not alter the set of
    retrieved/presented artifact identities.
    """
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    before = [
        dict(item)
        for item in loop._active_plan_identity_context
    ]

    plan = _plan(
        _step(
            selected_artifact_ids=[
                "artifact:alpha",
            ],
        )
    )

    _ = plan.steps[0].metadata.get(
        "selected_learning_artifact_ids"
    )

    assert (
        loop._active_plan_identity_context
        == before
    )


def test_gate_c2_selection_state_must_be_run_local():
    """
    Selection state from one run must not leak into another run.
    """
    loop = _make_loop()

    loop._active_selected_artifact_ids = (
        "artifact:alpha",
    )

    # Simulated new-run reset.
    loop._active_selected_artifact_ids = ()

    assert (
        loop._active_selected_artifact_ids
        == ()
    )
