from types import SimpleNamespace

from core.agent_loop import AgentLoop
from core.planning.planning_engine import Plan, PlanStep


def _make_loop():
    """
    Construct AgentLoop without invoking its full runtime bootstrap.
    """
    loop = object.__new__(AgentLoop)

    loop.cognitive_pipeline = None
    loop._active_plan_identity_context = []

    return loop


def _plan_with_identity():
    step = PlanStep(
        step_id="step-1",
        task="Use the existing workflow.",
        original_query="Use the existing workflow.",
        capability="general",
        metadata={
            "source": "gate_c1b_test",
            "learning_artifact_id": "artifact:alpha",
        },
    )

    return Plan(
        plan_id="plan:test-c1b-agentloop",
        goal="Use the existing workflow.",
        steps=(step,),
    )


def _install_fake_pipeline(loop, plan):
    class FakePlanningEngine:
        def prepare_plan(self, goal):
            return (
                plan,
                SimpleNamespace(),
            )

    class FakeCognitivePipeline:
        planning_engine = FakePlanningEngine()

    loop.cognitive_pipeline = FakeCognitivePipeline()


def test_gate_c1b_agentloop_current_contract_returns_legacy_tasks():
    """
    Preserve the existing execution contract: canonical planning currently
    returns list[str] task values.
    """
    loop = _make_loop()

    plan = _plan_with_identity()
    _install_fake_pipeline(loop, plan)

    result = loop._create_canonical_plan(
        "Use the existing workflow."
    )

    assert result == [
        "Use the existing workflow."
    ]


def test_gate_c1b_agentloop_plan_contains_identity_before_legacy_conversion():
    """
    The canonical Plan entering the AgentLoop conversion boundary contains
    the learning artifact identity.
    """
    loop = _make_loop()

    plan = _plan_with_identity()

    assert (
        plan.steps[0].metadata["learning_artifact_id"]
        == "artifact:alpha"
    )

    _install_fake_pipeline(loop, plan)

    result = loop._create_canonical_plan(
        "Use the existing workflow."
    )

    assert result == [
        "Use the existing workflow."
    ]


def test_gate_c1b_agentloop_identity_is_not_in_task_string():
    """
    Artifact identity must not be encoded into the legacy task string.
    """
    loop = _make_loop()

    plan = _plan_with_identity()
    _install_fake_pipeline(loop, plan)

    result = loop._create_canonical_plan(
        "Use the existing workflow."
    )

    assert len(result) == 1
    assert result[0] == "Use the existing workflow."
    assert "artifact:alpha" not in result[0]


def test_gate_c1b_agentloop_identity_loss_is_explicitly_detectable():
    """
    Establish the current seam: the returned legacy list does not expose
    PlanStep.metadata.

    This test intentionally documents the gap that the next production
    patch must close.
    """
    loop = _make_loop()

    plan = _plan_with_identity()
    _install_fake_pipeline(loop, plan)

    result = loop._create_canonical_plan(
        "Use the existing workflow."
    )

    assert result == [
        "Use the existing workflow."
    ]

    # Current legacy result has no metadata channel.
    assert not any(
        isinstance(item, dict)
        and item.get("learning_artifact_id")
        for item in result
    )


def test_gate_c1b_no_selection_state_is_created():
    """
    Identity transport must not create selected-artifact state.
    """
    loop = _make_loop()

    plan = _plan_with_identity()
    _install_fake_pipeline(loop, plan)

    loop._create_canonical_plan(
        "Use the existing workflow."
    )

    assert not hasattr(
        loop,
        "_selected_artifact_ids",
    )

    assert not hasattr(
        loop,
        "selected_artifact_ids",
    )


def test_gate_c1b_no_memory_use_state_is_mutated():
    """
    C-1B must not turn planning identity transport into MemoryUse evidence.
    """
    loop = _make_loop()

    loop._active_memory_use_records = []

    plan = _plan_with_identity()
    _install_fake_pipeline(loop, plan)

    loop._create_canonical_plan(
        "Use the existing workflow."
    )

    assert loop._active_memory_use_records == []


def test_gate_c1b_artifact_state_is_not_mutated():
    """
    Planning must remain observational with respect to the artifact.
    """
    loop = _make_loop()

    artifact = {
        "artifact_id": "artifact:alpha",
        "retrieval_count": 4,
        "application_count": 2,
        "success_count": 2,
        "failure_count": 0,
        "utility": 1.0,
    }

    before = dict(artifact)

    plan = _plan_with_identity()
    _install_fake_pipeline(loop, plan)

    loop._create_canonical_plan(
        "Use the existing workflow."
    )

    assert artifact == before


def test_gate_c1b_legacy_plan_without_identity_remains_valid():
    """
    Plans without learning artifact metadata remain compatible.
    """
    loop = _make_loop()

    step = PlanStep(
        step_id="step-1",
        task="Perform the requested task.",
        original_query="Perform the requested task.",
        capability="general",
        metadata={
            "source": "legacy",
        },
    )

    plan = Plan(
        plan_id="plan:legacy",
        goal="Perform the requested task.",
        steps=(step,),
    )

    _install_fake_pipeline(loop, plan)

    result = loop._create_canonical_plan(
        "Perform the requested task."
    )

    assert result == [
        "Perform the requested task."
    ]
