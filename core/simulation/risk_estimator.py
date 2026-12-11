class RiskEstimator:

    def __init__(self):

        print(
            "[RiskEstimator] Ready"
        )

    # ---------------------------------------------------------
    # ESTIMATE
    # ---------------------------------------------------------

    def estimate(
        self,
        predictions: list,
    ) -> dict:

        risks = []

        for prediction in predictions:

            if (
                prediction["confidence"]
                < 0.5
            ):

                risks.append({
                    "scenario":
                        prediction["scenario"],

                    "risk":
                        prediction["outcome"],
                })

        return {
            "identified_risks":
                risks
        }