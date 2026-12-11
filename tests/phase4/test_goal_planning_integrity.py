from core.planning.planning_engine import (
    PlanStep,
    PlanningEngine,
    Plan,
)


FILE_GOAL = (
    "Create a file named nexora_multistep.txt "
    "with exactly this content: "
    "Nexora multi-step prototype proof. "
    "Then read the file, summarize the actual file content "
    "in one sentence, and tell me the full path."
)


def test_arbitrary_goal_does_not_invent_research_plan():
    planner = PlanningEngine()

    goal = "Create a file named nexora_demo.txt"

    plan = planner.formulate_plan(
        goal,
        original_query=goal,
    )

    assert len(plan.steps) == 1
    assert plan.steps[0].task == goal
    assert plan.steps[0].original_query == goal

    assert "goal_contract" in plan.metadata
    assert (
        plan.metadata["goal_contract"]["original_query"]
        == goal
    )


def test_file_workflow_decomposes_into_goal_preserving_steps():
    planner = PlanningEngine()

    plan = planner.formulate_plan(
        FILE_GOAL,
        original_query=FILE_GOAL,
    )

    planner.validate_plan(plan)

    tasks = [
        step.task
        for step in plan.steps
    ]

    assert tasks == [
        (
            "Create file nexora_multistep.txt "
            "with exact content: "
            "Nexora multi-step prototype proof."
        ),
        "Read file nexora_multistep.txt",
        "Summarize file content from nexora_multistep.txt",
        "Report full path of nexora_multistep.txt",
    ]

    assert all(
        step.original_query == FILE_GOAL
        for step in plan.steps
    )

    assert plan.steps[0].capability == "file_write"
    assert plan.steps[1].capability == "file_read"


def test_file_workflow_dependencies_are_sequential_and_valid():
    planner = PlanningEngine()

    plan = planner.formulate_plan(
        FILE_GOAL,
        original_query=FILE_GOAL,
    )

    planner.validate_plan(plan)

    assert plan.steps[0].dependencies == ()
    assert plan.steps[1].dependencies == ("step-1",)
    assert plan.steps[2].dependencies == ("step-2",)
    assert plan.steps[3].dependencies == ("step-3",)


def test_planner_rejects_generic_fallback_drift():
    planner = PlanningEngine()

    valid = planner.formulate_plan(
        FILE_GOAL,
        original_query=FILE_GOAL,
    )

    bad_steps = list(valid.steps)

    bad_steps[0] = PlanStep(
        step_id=bad_steps[0].step_id,
        task="Research goal requirements",
        original_query=bad_steps[0].original_query,
        capability="research",
        dependencies=(),
        parallel_eligible=False,
        retry_limit=0,
        metadata={},
    )

    bad_plan = Plan(
        plan_id=valid.plan_id,
        goal=valid.goal,
        steps=tuple(bad_steps),
        metadata=valid.metadata,
    )

    try:
        planner.validate_plan(bad_plan)
    except ValueError as exc:
        assert "forbidden generic fallback" in str(exc).lower()
    else:
        raise AssertionError(
            "Planner accepted generic fallback drift."
        )


def test_planner_rejects_original_query_drift():
    planner = PlanningEngine()

    plan = planner.formulate_plan(
        FILE_GOAL,
        original_query=FILE_GOAL,
    )

    bad_steps = list(plan.steps)

    bad_steps[1] = PlanStep(
        step_id=bad_steps[1].step_id,
        task=bad_steps[1].task,
        original_query="unrelated query",
        capability=bad_steps[1].capability,
        dependencies=bad_steps[1].dependencies,
        parallel_eligible=bad_steps[1].parallel_eligible,
        retry_limit=bad_steps[1].retry_limit,
        fallback_step_id=bad_steps[1].fallback_step_id,
        inputs=bad_steps[1].inputs,
        metadata=bad_steps[1].metadata,
    )

    bad_plan = Plan(
        plan_id=plan.plan_id,
        goal=plan.goal,
        steps=tuple(bad_steps),
        metadata=plan.metadata,
    )

    try:
        planner.validate_plan(bad_plan)
    except ValueError as exc:
        assert "original_query drift" in str(exc)
    else:
        raise AssertionError(
            "Planner accepted original-query drift."
        )
