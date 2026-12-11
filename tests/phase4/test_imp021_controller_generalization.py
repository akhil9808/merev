from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmarkRegistry,
)

from core.self_improvement.self_modification_controller import (
    SelfModificationController,
)


def test_controller_exposes_benchmark_id_contract():

    assert hasattr(
        SelfModificationController,
        "evaluate_generalization",
    )


def test_unknown_benchmark_is_rejected():

    controller = object.__new__(
        SelfModificationController
    )

    try:

        controller.evaluate_generalization(
            {
                "status":
                    "candidate_ready",
            },
            "does-not-exist",
        )

    except KeyError as exc:

        assert (
            "unknown held-out benchmark"
            in str(exc)
        )

    else:

        raise AssertionError(
            "Expected KeyError"
        )


def test_registered_benchmark_is_system_owned():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-basic-v1"
        )
    )

    assert (
        benchmark.benchmark_id
        == "canary-basic-v1"
    )

    assert len(
        benchmark.scenarios
    ) == 3

    assert callable(
        benchmark.score_parser
    )


def test_non_ready_candidate_is_rejected():

    controller = object.__new__(
        SelfModificationController
    )

    try:

        controller.evaluate_generalization(
            {
                "status":
                    "candidate_failed",
            },
            "canary-basic-v1",
        )

    except ValueError as exc:

        assert (
            "candidate must be candidate_ready"
            in str(exc)
        )

    else:

        raise AssertionError(
            "Expected ValueError"
        )


def test_existing_constructor_remains_compatible():

    controller = (
        SelfModificationController()
    )

    assert controller is not None
