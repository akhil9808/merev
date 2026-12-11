class LongHorizonPlanner:

    def __init__(self):

        print(
            "[LongHorizonPlanner] Ready"
        )

    # ---------------------------------------------------------
    # PLAN
    # ---------------------------------------------------------

    def plan(
        self,
        strategic_focus: list,
    ) -> dict:

        roadmap = []

        for topic in strategic_focus:

            roadmap.append({
                "topic": topic,
                "priority": "high",
                "status": "active",
            })

        return {
            "roadmap": roadmap,
            "planning_depth":
                len(roadmap),
        }