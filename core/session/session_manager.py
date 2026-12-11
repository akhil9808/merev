from core.session.session_memory import (
    SessionMemory
)

from core.session.goal_tracker import (
    GoalTracker
)

from core.session.context_window import (
    ContextWindow
)

from core.runtime.runtime_brain import (
    RuntimeBrain
)


class SessionManager:

    def __init__(
        self,
        brain=None,
        session_memory=None,
    ):

        self.memory = (
            session_memory
            if session_memory is not None
            else SessionMemory()
        )

        self.goals = (
            GoalTracker()
        )

        self.context = (
            ContextWindow()
        )

        self.brain = (
            brain
            if brain is not None
            else RuntimeBrain()
        )

        print(
            "[SessionManager] Ready"
        )

    # ---------------------------------------------------------
    # THINK
    # ---------------------------------------------------------

    def think(
        self,
        query: str,
        limit: int = 5,
    ) -> dict:

        # ---------------------------------------------
        # SAVE QUERY
        # ---------------------------------------------

        self.memory.add_query(
            query
        )

        self.context.add(
            "user",
            query,
        )

        # ---------------------------------------------
        # GET ACTIVE GOALS
        # ---------------------------------------------

        goal_context = (
            self.goals.get_context()
        )

        # ---------------------------------------------
        # BUILD CONTEXT
        # ---------------------------------------------

        rolling_context = (
            self.context.build_context_text()
        )

        # ---------------------------------------------
        # ENHANCED QUERY
        # ---------------------------------------------

        enhanced_query = (
            query
            + "\n\n"
            + "ACTIVE GOALS:\n"
            + str(goal_context)
            + "\n\n"
            + "RECENT CONTEXT:\n"
            + rolling_context
        )

        # ---------------------------------------------
        # RUNTIME COGNITION
        # ---------------------------------------------

        result = self.brain.think(
            enhanced_query,
            limit=limit,
        )

        # ---------------------------------------------
        # STORE THOUGHTS
        # ---------------------------------------------

        synthesis = result.get(
            "synthesis",
            {}
        )

        concepts = synthesis.get(
            "concepts",
            []
        )

        observations = synthesis.get(
            "observations",
            []
        )

        for obs in observations:

            self.memory.add_thought(
                obs
            )

            self.context.add(
                "assistant",
                obs,
            )

        self.memory.add_concepts(
            concepts
        )

        return result

    # ---------------------------------------------------------
    # ADD GOAL
    # ---------------------------------------------------------

    def add_goal(
        self,
        goal: str,
        priority: str = "normal",
    ):

        self.goals.add_goal(
            goal=goal,
            priority=priority,
        )

    # ---------------------------------------------------------
    # COMPLETE GOAL
    # ---------------------------------------------------------

    def complete_goal(
        self,
        goal: str,
    ):

        self.goals.complete_goal(
            goal
        )

    # ---------------------------------------------------------
    # GET SESSION STATE
    # ---------------------------------------------------------

    def get_session_state(
        self,
    ) -> dict:

        return {
            "memory":
                self.memory.summary(),

            "goals":
                self.goals.summary(),

            "context":
                self.context.summary(),
        }

    # ---------------------------------------------------------
    # RESET SESSION
    # ---------------------------------------------------------

    def reset_session(
        self,
    ):

        self.memory.clear()

        self.context.clear()

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "status": "ready",
            "systems": [
                "working_memory",
                "goal_tracker",
                "context_window",
                "runtime_brain",
            ],
        }