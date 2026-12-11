class GoalReviewer:

    def __init__(self):

        print(
            "[GoalReviewer] Ready"
        )

    # ---------------------------------------------------------
    # REVIEW
    # ---------------------------------------------------------

    def review(
        self,
        goals: list,
    ) -> list:

        recommendations = []

        for goal in goals:

            recommendations.append(
                f"Continue progress toward: {goal}"
            )

        return recommendations