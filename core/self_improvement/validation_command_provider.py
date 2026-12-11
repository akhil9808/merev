from __future__ import annotations

from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmarkRegistry,
)


class ValidationCommandProvider:
    """Resolve explicitly governed regression commands for upgrade targets.

    This provider is intentionally fail-closed.

    It does not:
    - generate commands with an LLM,
    - discover arbitrary tests dynamically,
    - execute commands,
    - approve proposals,
    - select held-out benchmarks.

    Validation commands are sourced from the system-owned
    HeldOutBenchmarkRegistry. The provider only maps an explicitly
    registered upgrade target to an explicitly registered scenario.
    """

    _TARGET_SCENARIOS: dict[str, tuple[str, str]] = {
        "core/self_improvement/self_upgrade_canary.py": (
            "canary-safety-v1",
            "status-isolated",
        ),
    }

    @classmethod
    def resolve(
        cls,
        target_file: str,
    ) -> list[str] | None:
        """Return the governed regression command for a registered target."""
        normalized = str(target_file).replace("\\", "/").strip()

        mapping = cls._TARGET_SCENARIOS.get(normalized)
        if mapping is None:
            return None

        benchmark_id, scenario_id = mapping
        benchmark = HeldOutBenchmarkRegistry.get(benchmark_id)

        for scenario in benchmark.scenarios:
            if scenario.scenario_id == scenario_id:
                return list(scenario.command)

        return None

    @classmethod
    def is_registered(
        cls,
        target_file: str,
    ) -> bool:
        """Return whether the target has an explicit validation mapping."""
        return cls.resolve(target_file) is not None
