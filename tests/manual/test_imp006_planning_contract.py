"""
IMP-006 canonical PlanningEngine contract regression tests.

Validates:
- immutable canonical planning contracts
- canonical plan formulation
- canonical structural validation
- canonical cost estimation
- canonical preparation boundary
- legacy plan() compatibility
"""

from dataclasses import FrozenInstanceError

from core.planning.planning_engine import (
    Plan,
    PlanCostEstimate,
    PlanStep,
    PlanningEngine,
)


def test_canonical_contracts_are_immutable():
    step = PlanStep(
        step_id="step-1",
        task="Research topic",
        original_query="Research topic",
        capability="research",
    )

    try:
        step.task = "Changed"

    except FrozenInstanceError:
        pass

    else:
        raise AssertionError(
            "PlanStep is not immutable."
        )

    plan = Plan(
        plan_id="plan-test",
        goal="Test goal",
        steps=(step,),
    )

    try:
        plan.goal = "Changed"

    except FrozenInstanceError:
        pass

    else:
        raise AssertionError(
            "Plan is not immutable."
        )


def test_formulate_plan_returns_canonical_plan():
    engine = PlanningEngine()

    plan = engine.formulate_plan(
        "Research AI agents and summarize findings"
    )

    assert isinstance(
        plan,
        Plan,
    )

    assert plan.goal == (
        "Research AI agents and summarize findings"
    )

    assert plan.steps

    for step in plan.steps:

        assert isinstance(
            step,
            PlanStep,
        )

        assert step.step_id

        assert step.task

        assert step.capability


def test_validate_plan_accepts_valid_plan():
    engine = PlanningEngine()

    step_1 = PlanStep(
        step_id="step-1",
        task="Research topic",
        original_query="Research and summarize",
        capability="research",
    )

    step_2 = PlanStep(
        step_id="step-2",
        task="Summarize findings",
        original_query="Research and summarize",
        capability="summary",
        dependencies=(
            "step-1",
        ),
    )

    plan = Plan(
        plan_id="plan-valid",
        goal="Research and summarize",
        steps=(
            step_1,
            step_2,
        ),
    )

    assert (
        engine.validate_plan(
            plan
        )
        is True
    )


def test_validate_plan_rejects_unknown_dependency():
    engine = PlanningEngine()

    plan = Plan(
        plan_id="plan-invalid-dependency",
        goal="Test dependency",
        steps=(
            PlanStep(
                step_id="step-1",
                task="Research",
                original_query="Test dependency",
                capability="research",
                dependencies=(
                    "missing-step",
                ),
            ),
        ),
    )

    try:
        engine.validate_plan(
            plan
        )

    except ValueError:
        return

    raise AssertionError(
        "Unknown dependency was accepted."
    )


def test_validate_plan_rejects_unknown_fallback():
    engine = PlanningEngine()

    plan = Plan(
        plan_id="plan-invalid-fallback",
        goal="Test fallback",
        steps=(
            PlanStep(
                step_id="step-1",
                task="Research",
                original_query="Test fallback",
                capability="research",
                fallback_step_id=(
                    "missing-step"
                ),
            ),
        ),
    )

    try:
        engine.validate_plan(
            plan
        )

    except ValueError:
        return

    raise AssertionError(
        "Unknown fallback was accepted."
    )


def test_validate_plan_rejects_dependency_cycle():
    engine = PlanningEngine()

    plan = Plan(
        plan_id="plan-cycle",
        goal="Test cycle",
        steps=(
            PlanStep(
                step_id="step-1",
                task="First",
                original_query="Test cycle",
                capability="analysis",
                dependencies=(
                    "step-2",
                ),
            ),
            PlanStep(
                step_id="step-2",
                task="Second",
                original_query="Test cycle",
                capability="analysis",
                dependencies=(
                    "step-1",
                ),
            ),
        ),
    )

    try:
        engine.validate_plan(
            plan
        )

    except ValueError:
        return

    raise AssertionError(
        "Dependency cycle was accepted."
    )


def test_estimate_plan_cost_matches_structure():
    engine = PlanningEngine()

    plan = Plan(
        plan_id="plan-cost",
        goal="Test cost",
        steps=(
            PlanStep(
                step_id="step-1",
                task="Research",
                original_query="Test cost",
                capability="research",
                parallel_eligible=True,
                retry_limit=1,
            ),
            PlanStep(
                step_id="step-2",
                task="Analyze",
                original_query="Test cost",
                capability="analysis",
                retry_limit=2,
            ),
            PlanStep(
                step_id="step-3",
                task="Summarize",
                original_query="Test cost",
                capability="summary",
                parallel_eligible=True,
            ),
        ),
    )

    estimate = (
        engine.estimate_plan_cost(
            plan
        )
    )

    assert isinstance(
        estimate,
        PlanCostEstimate,
    )

    assert estimate.step_count == 3

    assert (
        estimate.estimated_model_calls
        == 3
    )

    assert (
        estimate.parallel_step_count
        == 2
    )

    assert estimate.retry_budget == 3


def test_prepare_plan_returns_valid_contract():
    engine = PlanningEngine()

    plan, estimate = (
        engine.prepare_plan(
            "Research AI agents and summarize findings"
        )
    )

    assert isinstance(
        plan,
        Plan,
    )

    assert isinstance(
        estimate,
        PlanCostEstimate,
    )

    assert (
        engine.validate_plan(
            plan
        )
        is True
    )

    assert (
        estimate.step_count
        == len(plan.steps)
    )


def test_legacy_plan_contract_remains_available():
    engine = PlanningEngine()

    result = engine.plan(
        "Research AI agents and summarize findings"
    )

    assert isinstance(
        result,
        dict,
    )

    assert set(
        result.keys()
    ) == {
        "goal",
        "tasks",
        "graph",
    }


def run_tests():
    tests = [
        test_canonical_contracts_are_immutable,
        test_formulate_plan_returns_canonical_plan,
        test_validate_plan_accepts_valid_plan,
        test_validate_plan_rejects_unknown_dependency,
        test_validate_plan_rejects_unknown_fallback,
        test_validate_plan_rejects_dependency_cycle,
        test_estimate_plan_cost_matches_structure,
        test_prepare_plan_returns_valid_contract,
        test_legacy_plan_contract_remains_available,
    ]

    failures = []

    for test in tests:

        try:
            test()

            print(
                "PASS:",
                test.__name__,
            )

        except Exception as exc:

            failures.append(
                (
                    test.__name__,
                    exc,
                )
            )

            print(
                "FAIL:",
                test.__name__,
                "->",
                repr(exc),
            )

    print()

    print(
        "Tests:",
        len(tests),
    )

    print(
        "Failures:",
        len(failures),
    )

    assert not failures, failures

    print(
        "PASS: IMP-006 canonical "
        "planning contract is stable."
    )


if __name__ == "__main__":
    run_tests()
