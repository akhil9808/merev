class SafeExecutor:

    def __init__(self):

        print(
            "[SafeExecutor] Ready"
        )

    def execute(
        self,
        proposals: list,
    ) -> list:

        results = []

        for proposal in proposals:

            results.append({
                "proposal": proposal,
                "status": "simulated",
            })

        return results