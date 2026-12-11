from dataclasses import (
    FrozenInstanceError,
)

from core.reflection.reflection_engine import (
    FailureAnalysis,
    QualityScore,
    ReflectionEngine,
    ReflectionRecord,
)


def create_engine():
    return ReflectionEngine()


def test_canonical_contracts_are_immutable():
    quality = QualityScore(
        overall_score=1.0,
        confidence_score=1.0,
        usefulness_score=1.0,
        efficiency_score=1.0,
        schema_compliance_score=1.0,
    )

    failure = FailureAnalysis(
        error_code="EXECUTION_FAILURE",
        pipeline_stage="execution",
        root_cause="execution failure",
        recoverable=False,
    )

    record = ReflectionRecord(
        trace_id="trace-immutable",
        quality_score=quality,
        failure_analysis=failure,
        goal_satisfied=False,
        confidence_verified=False,
        observations=(),
    )

    for (
        instance,
        attribute,
        value,
    ) in (
        (
            quality,
            "overall_score",
            0.0,
        ),
        (
            failure,
            "pipeline_stage",
            "planning",
        ),
        (
            record,
            "goal_satisfied",
            True,
        ),
    ):
        try:
            setattr(
                instance,
                attribute,
                value,
            )

        except FrozenInstanceError:
            continue

        raise AssertionError(
            f"{type(instance).__name__} "
            "is not immutable."
        )


def test_quality_score_high_quality_trace():
    engine = create_engine()

    result = engine.compute_quality_score(
        {
            "success": True,
            "confidence": 0.9,
            "usefulness": 1.0,
            "schema_compliance": 1.0,
            "retry_count": 0,
        }
    )

    assert isinstance(
        result,
        QualityScore,
    )

    assert result == QualityScore(
        overall_score=0.975,
        confidence_score=0.9,
        usefulness_score=1.0,
        efficiency_score=1.0,
        schema_compliance_score=1.0,
    )


def test_quality_score_failed_trace():
    engine = create_engine()

    result = engine.compute_quality_score(
        {
            "success": False,
            "confidence": 0.2,
            "retry_count": 2,
        }
    )

    assert result == QualityScore(
        overall_score=0.175,
        confidence_score=0.2,
        usefulness_score=0.0,
        efficiency_score=0.5,
        schema_compliance_score=0.0,
    )


def test_quality_score_is_bounded():
    engine = create_engine()

    result = engine.compute_quality_score(
        {
            "success": True,
            "confidence": 5.0,
            "usefulness": -10.0,
            "schema_compliance": 2.0,
            "retry_count": 100,
        }
    )

    assert (
        result.confidence_score
        == 1.0
    )

    assert (
        result.usefulness_score
        == 0.0
    )

    assert (
        result.schema_compliance_score
        == 1.0
    )

    assert (
        result.efficiency_score
        == 0.0
    )

    assert (
        0.0
        <= result.overall_score
        <= 1.0
    )


def test_quality_scoring_is_deterministic():
    engine = create_engine()

    trace = {
        "success": True,
        "confidence": 0.8,
        "usefulness": 0.9,
        "schema_compliance": 1.0,
        "retry_count": 1,
    }

    first = engine.compute_quality_score(
        trace
    )

    second = engine.compute_quality_score(
        trace
    )

    assert first == second


def test_failure_attribution_reasoning():
    engine = create_engine()

    result = engine.analyze_failure(
        "REASONING_ERROR",
        None,
    )

    assert isinstance(
        result,
        FailureAnalysis,
    )

    assert (
        result.pipeline_stage
        == "reasoning"
    )

    assert (
        result.recoverable
        is False
    )


def test_failure_attribution_planning():
    engine = create_engine()

    result = engine.analyze_failure(
        "PLAN_VALIDATION_ERROR",
        None,
    )

    assert (
        result.pipeline_stage
        == "planning"
    )


def test_failure_attribution_discovery():
    engine = create_engine()

    result = engine.analyze_failure(
        "CAPABILITY_NOT_FOUND",
        None,
    )

    assert (
        result.pipeline_stage
        == "discovery"
    )

    assert (
        result.recoverable
        is True
    )


def test_failure_attribution_execution():
    engine = create_engine()

    result = engine.analyze_failure(
        "TOOL_RUNTIME_ERROR",
        None,
    )

    assert (
        result.pipeline_stage
        == "execution"
    )

    assert (
        result.recoverable
        is True
    )


def test_failure_attribution_is_deterministic():
    engine = create_engine()

    first = engine.analyze_failure(
        "CAPABILITY_NOT_FOUND",
        None,
    )

    second = engine.analyze_failure(
        "CAPABILITY_NOT_FOUND",
        None,
    )

    assert first == second


def test_successful_trace_evaluation():
    engine = create_engine()

    result = engine.evaluate_trace(
        {
            "trace_id": "trace-success",
            "success": True,
            "confidence": 0.9,
            "usefulness": 1.0,
            "schema_compliance": 1.0,
            "retry_count": 0,
            "goal_satisfied": True,
            "confidence_verified": True,
            "observations": [
                "Execution completed.",
            ],
        }
    )

    assert isinstance(
        result,
        ReflectionRecord,
    )

    assert (
        result.trace_id
        == "trace-success"
    )

    assert (
        result.failure_analysis
        is None
    )

    assert (
        result.goal_satisfied
        is True
    )

    assert (
        result.confidence_verified
        is True
    )

    assert (
        result.observations
        == (
            "Execution completed.",
        )
    )


def test_failed_trace_evaluation():
    engine = create_engine()

    result = engine.evaluate_trace(
        {
            "trace_id": "trace-failure",
            "success": False,
            "error_code": (
                "CAPABILITY_NOT_FOUND"
            ),
            "confidence": 0.2,
            "retry_count": 1,
            "goal_satisfied": False,
        }
    )

    assert isinstance(
        result.failure_analysis,
        FailureAnalysis,
    )

    assert (
        result
        .failure_analysis
        .pipeline_stage
        == "discovery"
    )

    assert (
        result.goal_satisfied
        is False
    )


def test_default_failure_attribution():
    engine = create_engine()

    result = engine.evaluate_trace(
        {
            "trace_id": (
                "trace-default-failure"
            ),
            "success": False,
        }
    )

    assert (
        result
        .failure_analysis
        .error_code
        == "EXECUTION_FAILURE"
    )

    assert (
        result
        .failure_analysis
        .pipeline_stage
        == "execution"
    )


def test_evaluation_does_not_mutate_trace():
    engine = create_engine()

    trace = {
        "trace_id": "trace-mutation",
        "success": True,
        "confidence": 0.8,
        "observations": [
            "Original observation",
        ],
    }

    snapshot = {
        key: (
            list(value)
            if isinstance(
                value,
                list,
            )
            else value
        )
        for (
            key,
            value,
        ) in trace.items()
    }

    engine.evaluate_trace(
        trace
    )

    assert trace == snapshot


def test_missing_trace_id_is_rejected():
    engine = create_engine()

    try:
        engine.evaluate_trace(
            {
                "success": True,
            }
        )

    except ValueError:
        return

    raise AssertionError(
        "Missing trace_id was accepted."
    )


def test_legacy_reflection_api_remains_available():
    engine = create_engine()

    assert callable(
        engine.reflect
    )

    assert callable(
        engine.summary
    )


def test_reflection_is_execution_agnostic():
    engine = create_engine()

    forbidden = (
        "execute",
        "invoke",
        "run_tool",
        "retry_execution",
        "replan",
    )

    for name in forbidden:
        assert not hasattr(
            engine,
            name,
        ), (
            "ReflectionEngine unexpectedly "
            f"owns execution operation: {name}"
        )


def run_tests():
    tests = [
        test_canonical_contracts_are_immutable,
        test_quality_score_high_quality_trace,
        test_quality_score_failed_trace,
        test_quality_score_is_bounded,
        test_quality_scoring_is_deterministic,
        test_failure_attribution_reasoning,
        test_failure_attribution_planning,
        test_failure_attribution_discovery,
        test_failure_attribution_execution,
        test_failure_attribution_is_deterministic,
        test_successful_trace_evaluation,
        test_failed_trace_evaluation,
        test_default_failure_attribution,
        test_evaluation_does_not_mutate_trace,
        test_missing_trace_id_is_rejected,
        test_legacy_reflection_api_remains_available,
        test_reflection_is_execution_agnostic,
    ]

    failures = []

    for test in tests:
        try:
            test()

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
                repr(
                    exc
                ),
            )

        else:
            print(
                "PASS:",
                test.__name__,
            )

    print()
    print(
        "Tests:",
        len(
            tests
        ),
    )

    print(
        "Failures:",
        len(
            failures
        ),
    )

    assert not failures, failures

    print()
    print(
        "PASS: IMP-008 canonical reflection "
        "contract is stable."
    )


if __name__ == "__main__":
    run_tests()
