from core.simulation.world_model import (
    WorldModel
)

from core.simulation.scenario_generator import (
    ScenarioGenerator
)

from core.simulation.outcome_predictor import (
    OutcomePredictor
)

from core.simulation.strategy_simulator import (
    StrategySimulator
)

from core.simulation.risk_estimator import (
    RiskEstimator
)


class FutureStateEngine:

    def __init__(self):

        self.world_model = (
            WorldModel()
        )

        self.generator = (
            ScenarioGenerator()
        )

        self.predictor = (
            OutcomePredictor()
        )

        self.simulator = (
            StrategySimulator()
        )

        self.risk_estimator = (
            RiskEstimator()
        )

        print(
            "[FutureStateEngine] Ready"
        )

    # ---------------------------------------------------------
    # SIMULATE FUTURE
    # ---------------------------------------------------------

    def simulate_future(
        self,
        goal: str,
    ) -> dict:

        world_state = (
            self.world_model.get_state()
        )

        scenarios = (
            self.generator.generate(
                goal
            )
        )

        predictions = (
            self.predictor.predict(
                scenarios
            )
        )

        strategy = (
            self.simulator.simulate(
                predictions
            )
        )

        risks = (
            self.risk_estimator.estimate(
                predictions
            )
        )

        return {
            "world_state":
                world_state,

            "scenarios":
                scenarios,

            "predictions":
                predictions,

            "recommended":
                strategy,

            "risks":
                risks,
        }