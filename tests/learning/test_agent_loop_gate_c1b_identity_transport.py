from core.planning.planning_engine import Plan, PlanStep


def _step(
    *,
    step_id="step-1",
    task="Use the existing workflow.",
    artifact_id=None,
):
    metadata = {
        "source": "gate_c1b_test",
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


def test_gate_c1b_plan_step_can_carry_artifact_identity():
    """
    Canonical PlanStep metadata must be able to preserve the
    LearningArtifact identity independently from task text.
    """
    step = _step(
        artifact_id="artifact:alpha",
    )

    assert step.metadata["learning_artifact_id"] == "artifact:alpha"
    assert step.task == "Use the existing workflow."
    assert "artifact:alpha" not in step.task


def test_gate_c1b_plan_preserves_artifact_identity():
    """
    The immutable canonical Plan must preserve the identity carried
    by PlanStep.metadata.
    """
    step = _step(
        artifact_id="artifact:alpha",
    )

    plan = Plan(
        plan_id="plan:test-c1b",
        goal="Use the existing workflow.",
        steps=(step,),
    )

    assert len(plan.steps) == 1
    assert (
        plan.steps[0].metadata["learning_artifact_id"]
        == "artifact:alpha"
    )


def test_gate_c1b_multiple_steps_preserve_distinct_artifacts():
    """
    Different plan steps may preserve different artifact identities.
    """
    step_a = _step(
        step_id="step-1",
        task="Use the indexed source.",
        artifact_id="artifact:alpha",
    )

    step_b = _step(
        step_id="step-2",
        task="Validate the result.",
        artifact_id="artifact:beta",
    )

    plan = Plan(
        plan_id="plan:test-c1b-multi",
        goal="Complete the workflow.",
        steps=(step_a, step_b),
    )

    assert (
        plan.steps[0].metadata["learning_artifact_id"]
        == "artifact:alpha"
    )

    assert (
        plan.steps[1].metadata["learning_artifact_id"]
        == "artifact:beta"
    )


def test_gate_c1b_legacy_step_without_identity_remains_valid():
    """
    Existing PlanStep instances without learning-artifact identity
    remain valid and do not receive fabricated identity.
    """
    step = _step()

    assert "learning_artifact_id" not in step.metadata


def test_gate_c1b_identity_is_not_selection():
    """
    Carrying identity through PlanStep.metadata must not itself create
    selected-artifact state.
    """
    step = _step(
        artifact_id="artifact:alpha",
    )

    plan = Plan(
        plan_id="plan:test-c1b-selection-boundary",
        goal="Use the existing workflow.",
        steps=(step,),
    )

    assert (
        plan.steps[0].metadata["learning_artifact_id"]
        == "artifact:alpha"
    )

    # No selection field exists on PlanStep.
    assert not hasattr(
        plan.steps[0],
        "selected_artifact_ids",
    )


def test_gate_c1b_identity_does_not_modify_artifact_state():
    """
    Plan construction is observational with respect to the artifact.
    """
    artifact = {
        "artifact_id": "artifact:alpha",
        "retrieval_count": 4,
        "application_count": 1,
        "success_count": 1,
        "failure_count": 0,
        "utility": 1.0,
    }

    before = dict(artifact)

    step = _step(
        artifact_id=artifact["artifact_id"],
    )

    plan = Plan(
        plan_id="plan:test-c1b-immutable",
        goal="Use the existing workflow.",
        steps=(step,),
    )

    assert (
        plan.steps[0].metadata["learning_artifact_id"]
        == "artifact:alpha"
    )

    assert artifact == before


def test_gate_c1b_metadata_identity_is_exact():
    """
    Identity must be transported exactly, not transformed into
    a human-readable label or inferred value.
    """
    artifact_id = "artifact:canonical-123"

    step = _step(
        artifact_id=artifact_id,
    )

    assert (
        step.metadata["learning_artifact_id"]
        == artifact_id
    )


def test_gate_c1b_no_identity_is_inferred_from_task_text():
    """
    Similar task text must not manufacture an artifact identity.
    """
    step = PlanStep(
        step_id="step-1",
        task="Use artifact:alpha workflow.",
        original_query="test query",
        capability="general",
        metadata={
            "source": "gate_c1b_test",
        },
    )

    assert (
        "learning_artifact_id"
        not in step.metadata
    )
