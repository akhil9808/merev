from core.self_improvement.generalization_validator import (
    GeneralizationValidator,
)


def result(
    scenario,
    baseline,
    candidate,
    passed=True,
    executor="executor-a",
):

    return {
        "scenario_id": scenario,
        "baseline_score": baseline,
        "candidate_score": candidate,
        "passed": passed,
        "executor": executor,
    }


def test_insufficient_held_out_results_are_denied():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.5, 0.6),
                result("s2", 0.5, 0.6),
            ]
        )
    )

    assert decision.allowed is False


def test_generalizing_candidate_is_allowed():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.50, 0.60, True, "a"),
                result("s2", 0.60, 0.70, True, "b"),
                result("s3", 0.70, 0.75, True, "a"),
                result("s4", 0.40, 0.45, True, "b"),
            ]
        )
    )

    assert decision.allowed is True
    assert decision.pass_rate == 1.0
    assert decision.mean_delta > 0
    assert decision.executor_count == 2


def test_low_pass_rate_is_denied():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.5, 0.6, True),
                result("s2", 0.5, 0.4, False),
                result("s3", 0.5, 0.3, False),
                result("s4", 0.5, 0.4, False),
                result("s5", 0.5, 0.6, True),
            ]
        )
    )

    assert decision.allowed is False


def test_negative_mean_delta_is_denied():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.8, 0.7, False),
                result("s2", 0.8, 0.75, False),
                result("s3", 0.8, 0.85, True),
            ]
        )
    )

    assert decision.allowed is False


def test_single_large_regression_is_denied():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.50, 0.80, True, "a"),
                result("s2", 0.50, 0.80, True, "b"),
                result("s3", 0.50, 0.45, True, "a"),
                result("s4", 0.50, 0.80, True, "b"),
            ]
        )
    )

    assert decision.allowed is False


def test_executor_diversity_is_required_when_labels_present():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.5, 0.6, True, "a"),
                result("s2", 0.5, 0.6, True, "a"),
                result("s3", 0.5, 0.6, True, "a"),
            ]
        )
    )

    assert decision.allowed is False


def test_unlabeled_executor_results_remain_supported():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.5, 0.6, True, ""),
                result("s2", 0.5, 0.6, True, ""),
                result("s3", 0.5, 0.6, True, ""),
            ]
        )
    )

    assert decision.allowed is True


def test_malformed_result_is_denied():

    decision = (
        GeneralizationValidator.evaluate(
            [
                {"scenario_id": "s1"},
                {"scenario_id": "s2"},
                {"scenario_id": "s3"},
            ]
        )
    )

    assert decision.allowed is False


def test_non_numeric_scores_are_denied():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", "bad", 0.6),
                result("s2", 0.5, 0.6),
                result("s3", 0.5, 0.6),
            ]
        )
    )

    assert decision.allowed is False


def test_empty_results_are_denied():

    decision = (
        GeneralizationValidator.evaluate([])
    )

    assert decision.allowed is False


def test_decision_reports_metrics():

    decision = (
        GeneralizationValidator.evaluate(
            [
                result("s1", 0.50, 0.60, True, "a"),
                result("s2", 0.50, 0.55, True, "b"),
                result("s3", 0.50, 0.50, True, "a"),
            ]
        )
    )

    assert decision.held_out_count == 3
    assert decision.pass_rate == 1.0
    assert decision.mean_delta > 0
    assert decision.worst_delta == 0.0
    assert decision.executor_count == 2


def test_validator_does_not_modify_input():

    data = [
        result("s1", 0.5, 0.6, True, "a"),
        result("s2", 0.5, 0.6, True, "b"),
        result("s3", 0.5, 0.6, True, "a"),
    ]

    before = [
        dict(item)
        for item in data
    ]

    GeneralizationValidator.evaluate(
        data
    )

    assert data == before