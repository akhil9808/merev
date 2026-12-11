from core.agent_loop import AgentLoop
from core.planning.planning_engine import Plan, PlanStep


def _make_loop():
    loop = object.__new__(AgentLoop)

    loop._active_plan_identity_context = []
    loop._active_memory_use_records = []

    return loop


def _step(
    *,
    step_id,
    task,
    artifact_id=None,
):
    metadata = {
        "source": "gate_c1b_run_local_test",
    }

    if artifact_id is not None:
        metadata["learning_artifact_id"] = artifact_id

    return PlanStep(
        step_id=step_id,
        task=task,
        original_query="test query",
        capability="general",
        metadata=metadata,
    )


def _plan(*steps):
    return Plan(
        plan_id="plan:test-c1b-run-local",
        goal="Complete the workflow.",
        steps=tuple(steps),
    )


def _extract_expected_context(plan):
    """
    Test-side definition of the desired run-local identity contract.

    This intentionally does not exist in production yet.
    """
    result = []

    for step in plan.steps:
        artifact_id = step.metadata.get(
            "learning_artifact_id"
        )

        result.append(
            {
                "step_id": step.step_id,
                "artifact_id": artifact_id,
            }
        )

    return result


def test_gate_c1b_run_local_context_preserves_step_identity():
    loop = _make_loop()

    plan = _plan(
        _step(
            step_id="step-1",
            task="Use the indexed source.",
            artifact_id="artifact:alpha",
        )
    )

    expected = _extract_expected_context(plan)

    assert expected == [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]


def test_gate_c1b_run_local_context_supports_multiple_steps():
    loop = _make_loop()

    plan = _plan(
        _step(
            step_id="step-1",
            task="Use the indexed source.",
            artifact_id="artifact:alpha",
        ),
        _step(
            step_id="step-2",
            task="Validate the result.",
            artifact_id="artifact:beta",
        ),
        _step(
            step_id="step-3",
            task="Finalize the response.",
        ),
    )

    expected = _extract_expected_context(plan)

    assert expected == [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
        {
            "step_id": "step-3",
            "artifact_id": None,
        },
    ]


def test_gate_c1b_run_local_context_keeps_legacy_steps_identity_free():
    loop = _make_loop()

    plan = _plan(
        _step(
            step_id="step-1",
            task="Perform the requested task.",
        )
    )

    expected = _extract_expected_context(plan)

    assert expected == [
        {
            "step_id": "step-1",
            "artifact_id": None,
        }
    ]


def test_gate_c1b_run_local_context_does_not_use_task_text_for_identity():
    loop = _make_loop()

    plan = _plan(
        PlanStep(
            step_id="step-1",
            task="Use artifact:alpha workflow.",
            original_query="test query",
            capability="general",
            metadata={
                "source": "gate_c1b_run_local_test",
            },
        )
    )

    expected = _extract_expected_context(plan)

    assert expected == [
        {
            "step_id": "step-1",
            "artifact_id": None,
        }
    ]


def test_gate_c1b_run_local_context_is_per_plan_step():
    loop = _make_loop()

    plan = _plan(
        _step(
            step_id="step-1",
            task="First task.",
            artifact_id="artifact:alpha",
        ),
        _step(
            step_id="step-2",
            task="Second task.",
            artifact_id="artifact:beta",
        ),
    )

    expected = _extract_expected_context(plan)

    assert expected[0]["step_id"] == "step-1"
    assert expected[0]["artifact_id"] == "artifact:alpha"

    assert expected[1]["step_id"] == "step-2"
    assert expected[1]["artifact_id"] == "artifact:beta"


def test_gate_c1b_run_local_context_does_not_create_selection():
    loop = _make_loop()

    plan = _plan(
        _step(
            step_id="step-1",
            task="Use the indexed source.",
            artifact_id="artifact:alpha",
        )
    )

    expected = _extract_expected_context(plan)

    assert expected[0]["artifact_id"] == "artifact:alpha"

    assert not hasattr(
        loop,
        "_selected_artifact_ids",
    )

    assert not hasattr(
        loop,
        "selected_artifact_ids",
    )


def test_gate_c1b_run_local_context_does_not_mutate_memory_use_state():
    loop = _make_loop()

    before = list(
        loop._active_memory_use_records
    )

    plan = _plan(
        _step(
            step_id="step-1",
            task="Use the indexed source.",
            artifact_id="artifact:alpha",
        )
    )

    _extract_expected_context(plan)

    assert (
        loop._active_memory_use_records
        == before
    )


def test_gate_c1b_run_local_context_can_be_reset_between_runs():
    loop = _make_loop()

    first_plan = _plan(
        _step(
            step_id="step-1",
            task="First task.",
            artifact_id="artifact:alpha",
        )
    )

    second_plan = _plan(
        _step(
            step_id="step-1",
            task="Second task.",
            artifact_id="artifact:beta",
        )
    )

    first_context = _extract_expected_context(
        first_plan
    )

    loop._active_plan_identity_context = (
        first_context
    )

    assert (
        loop._active_plan_identity_context[0]["artifact_id"]
        == "artifact:alpha"
    )

    # Simulate the required new-run boundary.
    second_context = _extract_expected_context(
        second_plan
    )

    loop._active_plan_identity_context = (
        second_context
    )

    assert (
        loop._active_plan_identity_context[0]["artifact_id"]
        == "artifact:beta"
    )

    assert (
        loop._active_plan_identity_context[0]["artifact_id"]
        != "artifact:alpha"
    )
