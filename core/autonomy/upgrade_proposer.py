class UpgradeProposer:

    def __init__(self):

        print(
            "[UpgradeProposer] Ready"
        )

    def propose(
        self,
        comparison: dict,
    ) -> list:

        proposals = []

        for item in comparison.get(
            "recommended",
            []
        ):

            proposals.append(
                f"Upgrade proposal based on {item}"
            )

        return proposals