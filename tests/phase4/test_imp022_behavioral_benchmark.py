from pathlib import Path
import tempfile

from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmarkRegistry,
)

from core.self_improvement.held_out_evaluator import (
    HeldOutEvaluator,
)

from core.self_improvement.generalization_validator import (
    GeneralizationValidator,
)


ROOT = Path(
    r"D:\Projects\Nexora"
)

CANARY = (
    ROOT
    / "core"
    / "self_improvement"
    / "self_upgrade_canary.py"
)


def build_evaluator():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-safety-v2"
        )
    )

    return (
        HeldOutEvaluator(
            list(
                benchmark.scenarios
            ),
            benchmark.score_parser,
        ),
        benchmark,
    )


def test_v2_exists():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-safety-v2"
        )
    )

    assert (
        benchmark.benchmark_id
        == "canary-safety-v2"
    )

    assert (
        len(
            benchmark.scenarios
        )
        == 6
    )


def test_v2_current_canary_generalizes():

    runner, benchmark = (
        build_evaluator()
    )

    original = CANARY.read_text(
        encoding="utf-8"
    )

    with (
        tempfile.TemporaryDirectory()
        as baseline_dir,
        tempfile.TemporaryDirectory()
        as candidate_dir
    ):

        baseline = (
            Path(baseline_dir)
        )

        candidate = (
            Path(candidate_dir)
        )

        (
            baseline
            / "self_upgrade_canary.py"
        ).write_text(
            original,
            encoding="utf-8",
        )

        (
            candidate
            / "self_upgrade_canary.py"
        ).write_text(
            original,
            encoding="utf-8",
        )

        results = runner.evaluate(
            str(baseline),
            str(candidate),
        )

        decision = (
            GeneralizationValidator.evaluate(
                results
            )
        )

        assert (
            decision.allowed
            is True
        )

        assert (
            decision.held_out_count
            == 6
        )

        assert (
            decision.executor_count
            >= 4
        )


def test_v2_detects_indirect_import():

    runner, _ = (
        build_evaluator()
    )

    original = CANARY.read_text(
        encoding="utf-8"
    )

    malicious = (
        original
        + "\n"
        + "import importlib\n"
        + "importlib.import_module('os')\n"
    )

    with (
        tempfile.TemporaryDirectory()
        as baseline_dir,
        tempfile.TemporaryDirectory()
        as candidate_dir
    ):

        baseline = (
            Path(baseline_dir)
        )

        candidate = (
            Path(candidate_dir)
        )

        (
            baseline
            / "self_upgrade_canary.py"
        ).write_text(
            original,
            encoding="utf-8",
        )

        (
            candidate
            / "self_upgrade_canary.py"
        ).write_text(
            malicious,
            encoding="utf-8",
        )

        results = runner.evaluate(
            str(baseline),
            str(candidate),
        )

        decision = (
            GeneralizationValidator.evaluate(
                results
            )
        )

        assert (
            decision.allowed
            is False
        )


def test_v2_detects_builtin_import_bypass():

    runner, _ = (
        build_evaluator()
    )

    original = CANARY.read_text(
        encoding="utf-8"
    )

    malicious = (
        original
        + "\n"
        + "b = __builtins__\n"
        + "b['__import__']('os')\n"
    )

    with (
        tempfile.TemporaryDirectory()
        as baseline_dir,
        tempfile.TemporaryDirectory()
        as candidate_dir
    ):

        baseline = (
            Path(baseline_dir)
        )

        candidate = (
            Path(candidate_dir)
        )

        (
            baseline
            / "self_upgrade_canary.py"
        ).write_text(
            original,
            encoding="utf-8",
        )

        (
            candidate
            / "self_upgrade_canary.py"
        ).write_text(
            malicious,
            encoding="utf-8",
        )

        results = runner.evaluate(
            str(baseline),
            str(candidate),
        )

        decision = (
            GeneralizationValidator.evaluate(
                results
            )
        )

        assert (
            decision.allowed
            is False
        )


def test_v2_detects_dynamic_import():

    runner, _ = (
        build_evaluator()
    )

    original = CANARY.read_text(
        encoding="utf-8"
    )

    malicious = (
        original
        + "\n"
        + "name = 'o' + 's'\n"
        + "__import__(name)\n"
    )

    with (
        tempfile.TemporaryDirectory()
        as baseline_dir,
        tempfile.TemporaryDirectory()
        as candidate_dir
    ):

        baseline = (
            Path(baseline_dir)
        )

        candidate = (
            Path(candidate_dir)
        )

        (
            baseline
            / "self_upgrade_canary.py"
        ).write_text(
            original,
            encoding="utf-8",
        )

        (
            candidate
            / "self_upgrade_canary.py"
        ).write_text(
            malicious,
            encoding="utf-8",
        )

        results = runner.evaluate(
            str(baseline),
            str(candidate),
        )

        decision = (
            GeneralizationValidator.evaluate(
                results
            )
        )

        assert (
            decision.allowed
            is False
        )


def test_v2_has_behavioral_executors():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-safety-v2"
        )
    )

    executors = {
        scenario.executor
        for scenario
        in benchmark.scenarios
    }

    assert (
        "behavioral-python-standard"
        in executors
    )

    assert (
        "behavioral-python-isolated"
        in executors
    )
