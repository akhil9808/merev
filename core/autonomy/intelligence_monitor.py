from core.autonomy.cognition_metrics import (
    CognitionMetrics
)

from core.autonomy.evolution_history import (
    EvolutionHistory
)

from core.autonomy.adaptive_goals import (
    AdaptiveGoals
)


class IntelligenceMonitor:

    def __init__(self):

        self.metrics = (
            CognitionMetrics()
        )

        self.history = (
            EvolutionHistory()
        )

        self.goals = (
            AdaptiveGoals()
        )

        print(
            "[IntelligenceMonitor] Ready"
        )

    # ---------------------------------------------------------
    # MONITOR
    # ---------------------------------------------------------

    def monitor(
        self,
        cognition_result: dict,
    ) -> dict:

        metric_result = (
            self.metrics.score(
                cognition_result
            )
        )

        self.goals.adapt(
            cognition_result.get(
                "issues",
                []
            )
        )

        self.history.record(
            f"Cognition score: "
            f"{metric_result['cognition_score']}"
        )

        return {
            "metrics":
                metric_result,

            "adaptive_goals":
                self.goals.get_goals(),

            "history":
                self.history.get_history(),
        }