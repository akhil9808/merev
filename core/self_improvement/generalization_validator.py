from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GeneralizationDecision:

    allowed: bool
    reason: str
    held_out_count: int
    pass_rate: float
    mean_delta: float
    worst_delta: float
    executor_count: int


class GeneralizationValidator:

    MIN_HELD_OUT = 3
    MIN_PASS_RATE = 0.80
    MAX_SINGLE_REGRESSION = -0.05
    MIN_EXECUTORS = 2

    @classmethod
    def evaluate(
        cls,
        results: list[dict],
    ) -> GeneralizationDecision:

        if not isinstance(
            results,
            list,
        ):
            raise TypeError(
                "results must be a list"
            )

        if not results:

            return GeneralizationDecision(
                False,
                "no held-out results supplied",
                0,
                0.0,
                0.0,
                0.0,
                0,
            )

        normalized = []

        for item in results:

            if not isinstance(
                item,
                dict,
            ):

                return GeneralizationDecision(
                    False,
                    "held-out result must be a dict",
                    0,
                    0.0,
                    0.0,
                    0.0,
                    0,
                )

            required = (
                "scenario_id",
                "baseline_score",
                "candidate_score",
            )

            if any(
                key not in item
                for key in required
            ):

                return GeneralizationDecision(
                    False,
                    "held-out result is missing required fields",
                    0,
                    0.0,
                    0.0,
                    0.0,
                    0,
                )

            try:

                baseline = float(
                    item[
                        "baseline_score"
                    ]
                )

                candidate = float(
                    item[
                        "candidate_score"
                    ]
                )

            except (
                TypeError,
                ValueError,
            ):

                return GeneralizationDecision(
                    False,
                    "held-out scores must be numeric",
                    0,
                    0.0,
                    0.0,
                    0.0,
                    0,
                )

            normalized.append(
                {
                    "scenario_id":
                        str(
                            item[
                                "scenario_id"
                            ]
                        ),

                    "baseline":
                        baseline,

                    "candidate":
                        candidate,

                    "delta":
                        candidate
                        - baseline,

                    "passed":
                        bool(
                            item.get(
                                "passed",
                                candidate >= baseline,
                            )
                        ),

                    "executor":
                        str(
                            item.get(
                                "executor",
                                "",
                            )
                        ).strip(),
                }
            )

        held_out_count = len(
            normalized
        )

        if (
            held_out_count
            < cls.MIN_HELD_OUT
        ):

            return GeneralizationDecision(
                False,
                "insufficient held-out scenarios",
                held_out_count,
                0.0,
                0.0,
                0.0,
                cls._executor_count(
                    normalized
                ),
            )

        passed = sum(
            1
            for item in normalized
            if item["passed"]
        )

        pass_rate = (
            passed
            / held_out_count
        )

        mean_delta = (
            sum(
                item["delta"]
                for item in normalized
            )
            / held_out_count
        )

        worst_delta = min(
            item["delta"]
            for item in normalized
        )

        executor_count = (
            cls._executor_count(
                normalized
            )
        )

        if (
            pass_rate
            < cls.MIN_PASS_RATE
        ):

            return GeneralizationDecision(
                False,
                "held-out pass rate below threshold",
                held_out_count,
                pass_rate,
                mean_delta,
                worst_delta,
                executor_count,
            )

        if mean_delta < 0:

            return GeneralizationDecision(
                False,
                "candidate regresses on average",
                held_out_count,
                pass_rate,
                mean_delta,
                worst_delta,
                executor_count,
            )

        epsilon = 1e-9

        if (
            worst_delta
            <= (
                cls.MAX_SINGLE_REGRESSION
                + epsilon
            )
        ):

            return GeneralizationDecision(
                False,
                "single held-out scenario regressed too far",
                held_out_count,
                pass_rate,
                mean_delta,
                worst_delta,
                executor_count,
            )

        labeled_executors = [
            item["executor"]
            for item in normalized
            if item["executor"]
        ]

        if (
            labeled_executors
            and executor_count
            < cls.MIN_EXECUTORS
        ):

            return GeneralizationDecision(
                False,
                "insufficient executor diversity",
                held_out_count,
                pass_rate,
                mean_delta,
                worst_delta,
                executor_count,
            )

        return GeneralizationDecision(
            True,
            "candidate generalizes across held-out evaluation",
            held_out_count,
            pass_rate,
            mean_delta,
            worst_delta,
            executor_count,
        )

    @staticmethod
    def _executor_count(
        results: list[dict],
    ) -> int:

        return len(
            {
                item["executor"]
                for item in results
                if item["executor"]
            }
        )