from pprint import pprint

from core.multi_agent.agent_coordinator import (
    AgentCoordinator
)


print(
    "STARTING MULTI AGENT TEST"
)

system = AgentCoordinator()

result = system.coordinate(
    "improve autonomous planning"
)

print()
pprint(result)
