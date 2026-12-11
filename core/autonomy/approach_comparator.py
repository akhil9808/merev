class ApproachComparator:

    def __init__(self):

        print(
            "[ApproachComparator] Ready"
        )

    def compare(
        self,
        learnings: list,
    ) -> dict:

        return {
            "evaluated": len(learnings),
            "recommended":
                learnings[:1],
        }