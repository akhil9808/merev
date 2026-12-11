class ResearchStrategy:

    def __init__(self):

        print(
            "[ResearchStrategy] Ready"
        )

    # ---------------------------------------------------------
    # BUILD STRATEGY
    # ---------------------------------------------------------

    def build(
        self,
        gaps: list,
    ) -> dict:

        strategies = []

        for gap in gaps:

            strategies.append({
                "gap": gap,
                "priority": "high",
                "action":
                    f"Research improvement methods for {gap}",
            })

        return {
            "strategies": strategies
        }