class AdaptiveGoals:

    def __init__(self):

        self.goals = []

        print(
            "[AdaptiveGoals] Ready"
        )

    # ---------------------------------------------------------
    # ADD
    # ---------------------------------------------------------

    def add_goal(
        self,
        goal: str,
    ):

        if goal not in self.goals:

            self.goals.append(
                goal
            )

    # ---------------------------------------------------------
    # ADAPT
    # ---------------------------------------------------------

    def adapt(
        self,
        issues: list,
    ):

        for issue in issues:

            if "semantic" in issue.lower():

                self.add_goal(
                    "Improve semantic cognition"
                )

            if "memory" in issue.lower():

                self.add_goal(
                    "Improve memory retrieval"
                )

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get_goals(self):

        return self.goals