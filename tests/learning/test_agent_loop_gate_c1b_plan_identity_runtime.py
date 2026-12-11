from types import SimpleNamespace

from core.agent_loop import AgentLoop
from core.planning.planning_engine import Plan, PlanStep


def _make_loop():
    loop = object.__new__(AgentLoop)

    loop.cognitive_pipeline = None
    loop._active_plan_identity_context = []
    loop._active_memory_use_records = []

    return loop


def _install_pipeline(loop, plan):
    class FakePlanningEngine:
        def prepare_plan(self, goal):
            return (
                plan,
                SimpleNamespace(),
            )

    class FakeCognitivePipeline:
        planning_engine = FakePlanningEngine()

    loop.cognitive_pipeline = FakeCognitivePipeline()


def _plan():
    return Plan(
        plan_id="plan:test-c1b-runtime",
        goal="Complete the workflow.",
        steps=(
            PlanStep(
                step_id="step-1",
                task="Use the indexed source.",
                original_query="Complete the workflow.",
                capability="general",
                metadata={
                    "source": "gate_c1b_runtime_test",
                    "learning_artifact_id": "artifact:alpha",
                },
            ),
            PlanStep(
                step_id="step-2",
                task="Validate the result.",
                original_query="Complete the workflow.",
                capability="general",
                metadata={
                    "source": "gate_c1b_runtime_test",
                    "learning_artifact_id": "artifact:beta",
                },
            ),
            PlanStep(
                step_id="step-3",
                task="Finalize the response.",
                original_query="Complete the workflow.",
                capability="general",
                metadata={
                    "source": "gate_c1b_runtime_test",
                },
            ),
        ),
    )


def test_gate_c1b_runtime_preserves_identity_per_plan_step():
    loop = _make_loop()
    plan = _plan()

    _install_pipeline(
        loop,
        plan,
    )

    result = loop._create_canonical_plan(
        "Complete the workflow."
    )

    assert result == [
        "Use the indexed source.",
        "Validate the result.",
        "Finalize the response.",
    ]

    assert loop._active_plan_identity_context == [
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


def test_gate_c1b_runtime_identity_is_not_encoded_into_tasks():
    loop = _make_loop()
    plan = _plan()

    _install_pipeline(
        loop,
        plan,
    )

    result = loop._create_canonical_plan(
        "Complete the workflow."
    )

    assert all(
        "artifact:" not in task
        for task in result
    )


def test_gate_c1b_runtime_legacy_step_has_no_fabricated_identity():
    loop = _make_loop()

    plan = Plan(
        plan_id="plan:test-c1b-legacy",
        goal="Perform the task.",
        steps=(
            PlanStep(
                step_id="step-1",
                task="Perform the task.",
                original_query="Perform the task.",
                capability="general",
                metadata={
                    "source": "legacy",
                },
            ),
        ),
    )

    _install_pipeline(
        loop,
        plan,
    )

    loop._create_canonical_plan(
        "Perform the task."
    )

    assert loop._active_plan_identity_context == [
        {
            "step_id": "step-1",
            "artifact_id": None,
        }
    ]


def test_gate_c1b_runtime_context_resets_when_new_plan_is_created():
    loop = _make_loop()

    first_plan = Plan(
        plan_id="plan:first",
        goal="First workflow.",
        steps=(
            PlanStep(
                step_id="step-1",
                task="First task.",
                original_query="First workflow.",
                capability="general",
                metadata={
                    "learning_artifact_id": "artifact:alpha",
                },
            ),
        ),
    )

    second_plan = Plan(
        plan_id="plan:second",
        goal="Second workflow.",
        steps=(
            PlanStep(
                step_id="step-1",
                task="Second task.",
                original_query="Second workflow.",
                capability="general",
                metadata={
                    "learning_artifact_id": "artifact:beta",
                },
            ),
        ),
    )

    _install_pipeline(
        loop,
        first_plan,
    )

    loop._create_canonical_plan(
        "First workflow."
    )

    assert loop._active_plan_identity_context == [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    _install_pipeline(
        loop,
        second_plan,
    )

    loop._create_canonical_plan(
        "Second workflow."
    )

    assert loop._active_plan_identity_context == [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:beta",
        }
    ]


def test_gate_c1b_runtime_planning_does_not_create_selection():
    loop = _make_loop()
    plan = _plan()

    _install_pipeline(
        loop,
        plan,
    )

    loop._create_canonical_plan(
        "Complete the workflow."
    )

    assert not hasattr(
        loop,
        "_selected_artifact_ids",
    )

    assert not hasattr(
        loop,
        "selected_artifact_ids",
    )


def test_gate_c1b_runtime_planning_does_not_mutate_memory_use():
    loop = _make_loop()
    loop._active_memory_use_records = []

    plan = _plan()

    _install_pipeline(
        loop,
        plan,
    )

    loop._create_canonical_plan(
        "Complete the workflow."
    )

    assert loop._active_memory_use_records == []


def test_gate_c1b_runtime_planning_does_not_mutate_artifact_counters():
    loop = _make_loop()

    artifact = {
        "artifact_id": "artifact:alpha",
        "retrieval_count": 7,
        "application_count": 2,
        "success_count": 2,
        "failure_count": 0,
        "utility": 1.0,
    }

    before = dict(artifact)

    plan = _plan()

    _install_pipeline(
        loop,
        plan,
    )

    loop._create_canonical_plan(
        "Complete the workflow."
    )

    assert artifact == before


def test_gate_c1b_runtime_pipeline_failure_clears_identity_context():
    loop = _make_loop()

    class BrokenPlanningEngine:
        def prepare_plan(self, goal):
            raise RuntimeError(
                "intentional C-1B planning failure"
            )

    class BrokenCognitivePipeline:
        planning_engine = BrokenPlanningEngine()

    loop.cognitive_pipeline = BrokenCognitivePipeline()

    loop._active_plan_identity_context = [
        {
            "step_id": "old-step",
            "artifact_id": "artifact:old",
        }
    ]

    result = loop._create_canonical_plan(
        "This should fail."
    )

    assert result is None
    assert loop._active_plan_identity_context == []


def test_gate_c1b_runtime_no_pipeline_clears_identity_context():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "old-step",
            "artifact_id": "artifact:old",
        }
    ]

    loop.cognitive_pipeline = None

    result = loop._create_canonical_plan(
        "No planner available."
    )

    assert result is None
    assert loop._active_plan_identity_context == []
