class StrategySimulator:

    def __init__(self):

        print(
            "[StrategySimulator] Ready"
        )

    # ---------------------------------------------------------
    # SIMULATE
    # ---------------------------------------------------------

    def simulate(
        self,
        predictions: list,
    ) -> dict:

        best = None

        for prediction in predictions:

            if best is None:

                best = prediction

            elif (
                prediction["confidence"]
                >
                best["confidence"]
            ):

                best = prediction

        return {
            "recommended_strategy": best
        }