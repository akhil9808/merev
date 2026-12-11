from core.agents.goal_executor import (
    GoalExecutor
)

from core.agents.tool_manager import (
    ToolManager
)

from core.agents.autonomous_loop import (
    AutonomousLoop
)

from core.reasoning.reasoning_engine import (
    ReasoningEngine
)


class AgentRuntime:

    def __init__(self):

        self.executor = (
            GoalExecutor()
        )

        self.tools = (
            ToolManager()
        )

        self.loop = (
            AutonomousLoop()
        )

        self.reasoning = (
            ReasoningEngine()
        )

        print(
            "[AgentRuntime] Ready"
        )

    def run_goal(
        self,
        goal: str,
    ) -> dict:

        reasoning = (
            self.reasoning.reason(
                goal
            )
        )

        execution = (
            self.executor.execute(
                goal
            )
        )

        cycle = self.loop.step()

        return {
            "reasoning": reasoning,
            "execution": execution,
            "cycle": cycle,
        }
