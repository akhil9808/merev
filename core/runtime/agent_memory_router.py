from core.runtime.runtime_brain import (
    RuntimeBrain
)


class AgentMemoryRouter:

    def __init__(
        self,
        brain=None,
    ):

        self.brain = (
            brain
            if brain is not None
            else RuntimeBrain()
        )

    # ---------------------------------------------------------
    # ROUTE MEMORY
    # ---------------------------------------------------------

    def route_memory(
        self,
        runtime_id,
        agent_name,
        content,
    ):

        category = (
            f"agent:{agent_name}"
        )

        return self.brain.store_thought(
            runtime_id=runtime_id,
            thought=content,
            category=category,
        )

    # ---------------------------------------------------------
    # GET AGENT MEMORIES
    # ---------------------------------------------------------

    def get_agent_memories(
        self,
        runtime_id,
    ):

        return self.brain.get_memories(
            runtime_id
        )

    # ---------------------------------------------------------
    # GET STATE
    # ---------------------------------------------------------

    def get_runtime_state(
        self,
        runtime_id,
    ):

        return self.brain.get_state(
            runtime_id
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return self.brain.summary()