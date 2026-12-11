from core.multi_agent.shared_memory import (
    SharedMemory
)

from core.multi_agent.role_manager import (
    RoleManager
)

from core.multi_agent.consensus_engine import (
    ConsensusEngine
)


class AgentCoordinator:

    def __init__(self):

        self.shared_memory = (
            SharedMemory()
        )

        self.roles = (
            RoleManager()
        )

        self.consensus = (
            ConsensusEngine()
        )

        print(
            "[AgentCoordinator] Ready"
        )

    def coordinate(
        self,
        task: str,
    ) -> dict:

        agents = (
            self.roles.assign_roles()
        )

        proposals = []

        for agent in agents:

            proposal = (
                f"{agent} proposes solution for {task}"
            )

            proposals.append(
                proposal
            )

            self.shared_memory.add(
                proposal
            )

        consensus = (
            self.consensus.resolve(
                proposals
            )
        )

        return {
            "agents": agents,
            "consensus": consensus,
            "shared_memory": self.shared_memory.get_all(),
        }
