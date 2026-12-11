from __future__ import annotations

from dataclasses import dataclass
import subprocess
from typing import Callable


@dataclass(frozen=True)
class HeldOutScenario:
    scenario_id: str
    command: list[str]
    executor: str = "default"


@dataclass(frozen=True)
class HeldOutResult:
    scenario_id: str
    executor: str
    baseline_score: float
    candidate_score: float
    passed: bool


class HeldOutEvaluator:
    """
    Independent evaluator for generalization evidence.

    The evaluator owns the scenario set and executes baseline and
    candidate runs independently. The candidate does not supply its
    own scores.
    """

    def __init__(
        self,
        scenarios: list[HeldOutScenario],
        score_parser: Callable[[str], float],
    ) -> None:

        if not isinstance(
            scenarios,
            list,
        ):
            raise TypeError(
                "scenarios must be a list"
            )

        if not scenarios:
            raise ValueError(
                "at least one held-out scenario is required"
            )

        if not callable(
            score_parser
        ):
            raise TypeError(
                "score_parser must be callable"
            )

        self._scenarios = tuple(
            scenarios
        )

        self._score_parser = (
            score_parser
        )

    def evaluate(
        self,
        baseline_workspace: str,
        candidate_workspace: str,
    ) -> list[dict]:

        results: list[dict] = []

        for scenario in self._scenarios:

            baseline_score = (
                self._run_scenario(
                    scenario,
                    baseline_workspace,
                )
            )

            candidate_score = (
                self._run_scenario(
                    scenario,
                    candidate_workspace,
                )
            )

            results.append(
                {
                    "scenario_id":
                        scenario.scenario_id,

                    "baseline_score":
                        baseline_score,

                    "candidate_score":
                        candidate_score,

                    "passed":
                        candidate_score >= baseline_score,

                    "executor":
                        scenario.executor,
                }
            )

        return results

    def _run_scenario(
        self,
        scenario: HeldOutScenario,
        workspace: str,
    ) -> float:

        result = subprocess.run(
            scenario.command,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=120,
        )

        if result.returncode != 0:
            raise RuntimeError(
                (
                    "Held-out scenario failed: "
                    f"{scenario.scenario_id}"
                )
            )

        return float(
            self._score_parser(
                result.stdout
            )
        )