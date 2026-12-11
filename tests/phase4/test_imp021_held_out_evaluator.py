from pathlib import Path
from tempfile import TemporaryDirectory

from core.self_improvement.held_out_evaluator import (
    HeldOutEvaluator,
    HeldOutScenario,
)


def parse_score(stdout: str) -> float:
    return float(
        stdout.strip()
    )


def command_for(score: float) -> list[str]:
    return [
        "python",
        "-c",
        f"print({score})",
    ]


def test_held_out_evaluator_owns_scenarios():

    scenarios = [
        HeldOutScenario(
            "s1",
            command_for(0.5),
            "executor-a",
        ),
        HeldOutScenario(
            "s2",
            command_for(0.6),
            "executor-b",
        ),
        HeldOutScenario(
            "s3",
            command_for(0.7),
            "executor-a",
        ),
    ]

    evaluator = HeldOutEvaluator(
        scenarios,
        parse_score,
    )

    assert len(
        evaluator._scenarios
    ) == 3


def test_baseline_and_candidate_are_evaluated_independently():

    scenarios = [
        HeldOutScenario(
            "s1",
            command_for(0.5),
            "executor-a",
        ),
        HeldOutScenario(
            "s2",
            command_for(0.6),
            "executor-b",
        ),
        HeldOutScenario(
            "s3",
            command_for(0.7),
            "executor-a",
        ),
    ]

    evaluator = HeldOutEvaluator(
        scenarios,
        parse_score,
    )

    with TemporaryDirectory() as baseline:
        with TemporaryDirectory() as candidate:

            results = evaluator.evaluate(
                baseline,
                candidate,
            )

    assert len(
        results
    ) == 3

    assert all(
        "baseline_score" in item
        for item in results
    )

    assert all(
        "candidate_score" in item
        for item in results
    )


def test_executor_identity_is_preserved():

    scenarios = [
        HeldOutScenario(
            "s1",
            command_for(0.5),
            "executor-a",
        ),
        HeldOutScenario(
            "s2",
            command_for(0.5),
            "executor-b",
        ),
        HeldOutScenario(
            "s3",
            command_for(0.5),
            "executor-a",
        ),
    ]

    evaluator = HeldOutEvaluator(
        scenarios,
        parse_score,
    )

    with TemporaryDirectory() as baseline:
        with TemporaryDirectory() as candidate:

            results = evaluator.evaluate(
                baseline,
                candidate,
            )

    assert [
        item["executor"]
        for item in results
    ] == [
        "executor-a",
        "executor-b",
        "executor-a",
    ]


def test_candidate_passes_when_score_matches_baseline():

    scenarios = [
        HeldOutScenario(
            "s1",
            command_for(0.5),
            "executor-a",
        ),
        HeldOutScenario(
            "s2",
            command_for(0.5),
            "executor-b",
        ),
        HeldOutScenario(
            "s3",
            command_for(0.5),
            "executor-a",
        ),
    ]

    evaluator = HeldOutEvaluator(
        scenarios,
        parse_score,
    )

    with TemporaryDirectory() as baseline:
        with TemporaryDirectory() as candidate:

            results = evaluator.evaluate(
                baseline,
                candidate,
            )

    assert all(
        item["passed"]
        for item in results
    )


def test_custom_score_parser_is_used():

    scenarios = [
        HeldOutScenario(
            "s1",
            command_for(7),
            "executor-a",
        ),
        HeldOutScenario(
            "s2",
            command_for(8),
            "executor-b",
        ),
        HeldOutScenario(
            "s3",
            command_for(9),
            "executor-a",
        ),
    ]

    calls = []

    def parser(stdout: str) -> float:
        calls.append(stdout)
        return float(stdout.strip())

    evaluator = HeldOutEvaluator(
        scenarios,
        parser,
    )

    with TemporaryDirectory() as baseline:
        with TemporaryDirectory() as candidate:

            evaluator.evaluate(
                baseline,
                candidate,
            )

    assert len(calls) == 6


def test_empty_scenario_list_is_rejected():

    try:

        HeldOutEvaluator(
            [],
            parse_score,
        )

    except ValueError as exc:

        assert (
            "at least one"
            in str(exc)
        )

    else:

        raise AssertionError(
            "Expected ValueError"
        )


def test_invalid_score_parser_is_rejected():

    try:

        HeldOutEvaluator(
            [
                HeldOutScenario(
                    "s1",
                    command_for(0.5),
                )
            ],
            None,
        )

    except TypeError as exc:

        assert (
            "score_parser"
            in str(exc)
        )

    else:

        raise AssertionError(
            "Expected TypeError"
        )


def test_invalid_scenarios_type_is_rejected():

    try:

        HeldOutEvaluator(
            "not-a-list",
            parse_score,
        )

    except TypeError as exc:

        assert (
            "scenarios"
            in str(exc)
        )

    else:

        raise AssertionError(
            "Expected TypeError"
        )


def test_inputs_are_not_mutated():

    scenarios = [
        HeldOutScenario(
            "s1",
            command_for(0.5),
            "executor-a",
        ),
    ]

    before = list(
        scenarios
    )

    evaluator = HeldOutEvaluator(
        scenarios,
        parse_score,
    )

    with TemporaryDirectory() as baseline:
        with TemporaryDirectory() as candidate:

            evaluator.evaluate(
                baseline,
                candidate,
            )

    assert scenarios == before