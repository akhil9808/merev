from pprint import pprint

from core.agents.agent_runtime import (
    AgentRuntime
)


print(
    "STARTING AGENT RUNTIME TEST"
)

runtime = AgentRuntime()

result = runtime.run_goal(
    "improve autonomous rag cognition"
)

print()
pprint(result)
