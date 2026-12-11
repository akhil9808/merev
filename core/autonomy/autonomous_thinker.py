from core.autonomy.continuous_loop import (
    ContinuousLoop
)

from core.autonomy.self_monitor import (
    SelfMonitor
)

from core.autonomy.goal_reviewer import (
    GoalReviewer
)

from core.autonomy.research_director import (
    ResearchDirector
)

from core.runtime.runtime_brain import (
    RuntimeBrain
)


class AutonomousThinker:

    def __init__(

        self,

        brain=None,
    ):

        self.loop = (
            ContinuousLoop()
        )

        self.monitor = (
            SelfMonitor()
        )

        self.goal_reviewer = (
            GoalReviewer()
        )

        self.research = (
            ResearchDirector()
        )

        if brain is None:
            raise ValueError(
                "AutonomousThinker requires the canonical "
                "RuntimeBrain supplied by the composition root."
            )

        self.brain = brain

        print(
            "[AutonomousThinker] Ready"
        )

    # ---------------------------------------------------------
    # THINK CYCLE
    # ---------------------------------------------------------

    def think_cycle(
        self,
        query: str,
        goals: list,
    ) -> dict:

        cycle = (
            self.loop.step()
        )

        thought = (
            self.brain.think(
                query
            )
        )

        issues = (
            self.monitor.analyze(
                thought
            )
        )

        research_topics = (
            self.research.direct(
                issues
            )
        )

        goal_review = (
            self.goal_reviewer.review(
                goals
            )
        )

        return {
            "cycle": cycle,
            "thought": thought,
            "issues": issues,
            "research_topics": research_topics,
            "goal_review": goal_review,
        }
