from core.autonomy.autonomous_thinker import (
    AutonomousThinker
)


class AutonomousCycle:

    def __init__(

        self,

        thinker=None,
    ):

        self.thinker = (
            thinker
            if thinker
            else AutonomousThinker()
        )

        print(
            "[AutonomousCycle] Ready"
        )
    # ---------------------------------------------------------
    # RUN
    # ---------------------------------------------------------

    def run(
        self,
        query: str,
        goals: list,
    ) -> dict:

        return self.thinker.think_cycle(
            query=query,
            goals=goals,
        )