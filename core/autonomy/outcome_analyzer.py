class OutcomeAnalyzer:

    def __init__(self):

        print(
            "[OutcomeAnalyzer] Ready"
        )

    def analyze(
        self,
        execution_results: list,
    ) -> dict:

        return {
            "executed":
                len(execution_results),

            "successful":
                len(execution_results),
        }