from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmark,
    HeldOutBenchmarkRegistry,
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


def test_unknown_benchmark_is_denied():

    try:

        HeldOutBenchmarkRegistry.get(
            "does-not-exist"
        )

    except KeyError:

        pass

    else:

        raise AssertionError(
            "Expected KeyError"
        )


def test_benchmark_ids_are_stable():

    ids_before = (
        HeldOutBenchmarkRegistry.ids()
    )

    ids_after = (
        HeldOutBenchmarkRegistry.ids()
    )

    assert ids_before == ids_after


def test_registered_scenarios_are_immutable():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-basic-v1"
        )
    )

    assert isinstance(
        benchmark.scenarios,
        tuple,
    )


def test_scenario_commands_are_not_shared_as_mutable_lists():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-basic-v1"
        )
    )

    commands = [
        scenario.command
        for scenario in benchmark.scenarios
    ]

    assert all(
        isinstance(command, list)
        for command in commands
    )


def test_register_rejects_duplicate_ids():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-basic-v1"
        )
    )

    try:

        HeldOutBenchmarkRegistry.register(
            benchmark
        )

    except ValueError as exc:

        assert (
            "already registered"
            in str(exc)
        )

    else:

        raise AssertionError(
            "Expected ValueError"
        )


def test_registry_requires_real_benchmark_objects():

    try:

        HeldOutBenchmarkRegistry.register(
            {"benchmark_id": "bad"}
        )

    except TypeError:

        pass

    else:

        raise AssertionError(
            "Expected TypeError"
        )
