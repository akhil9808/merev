class PriorityRebalancer:

    def __init__(self):

        print(
            "[PriorityRebalancer] Ready"
        )

    # ---------------------------------------------------------
    # REBALANCE
    # ---------------------------------------------------------

    def rebalance(
        self,
        roadmap: dict,
    ) -> dict:

        priorities = []

        for item in roadmap.get(
            "roadmap",
            []
        ):

            priorities.append({
                "topic":
                    item["topic"],

                "priority_score":
                    10,
            })

        return {
            "priorities":
                priorities
        }