class OutcomePredictor:

    def __init__(self):

        print(
            "[OutcomePredictor] Ready"
        )

    # ---------------------------------------------------------
    # PREDICT
    # ---------------------------------------------------------

    def predict(
        self,
        scenarios: list,
    ) -> list:

        predictions = []

        for scenario in scenarios:

            if "successful" in scenario:

                predictions.append({
                    "scenario": scenario,
                    "outcome": "high-value improvement",
                    "confidence": 0.9,
                })

            elif "partial" in scenario:

                predictions.append({
                    "scenario": scenario,
                    "outcome": "moderate improvement",
                    "confidence": 0.6,
                })

            else:

                predictions.append({
                    "scenario": scenario,
                    "outcome": "system instability risk",
                    "confidence": 0.4,
                })

        return predictions