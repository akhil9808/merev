import traceback
from typing import Callable, Dict, Optional

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.runtime_policy import (
    RuntimePolicy
)

from core.runtime.worker_manager import (
    WorkerManager
)


class AgentBridge:

    def __init__(
        self,
        kernel: RuntimeKernel,
        worker_manager: WorkerManager,
    ):

        self.kernel = kernel

        self.worker_manager = worker_manager

        self._agents: Dict[str, dict] = {}

    # ---------------------------------------------------------
    # REGISTER AGENT
    # ---------------------------------------------------------

    def register_agent(
        self,
        agent_name: str,
        callable_fn: Callable,
        policy: Optional[RuntimePolicy] = None,
        metadata: Optional[dict] = None,
    ):

        if agent_name in self._agents:

            raise ValueError(
                f"Agent already registered: "
                f"{agent_name}"
            )

        self.worker_manager.register(
            worker_name=agent_name,
            callable_fn=callable_fn,
            metadata=metadata or {},
        )

        self._agents[agent_name] = {
            "policy": policy,
            "metadata": metadata or {},
        }

        print(
            "[AgentBridge] "
            f"Registered agent: {agent_name}"
        )

    # ---------------------------------------------------------
    # UNREGISTER AGENT
    # ---------------------------------------------------------

    def unregister_agent(
        self,
        agent_name: str,
    ):

        if agent_name not in self._agents:

            return False

        self.worker_manager.unregister(
            agent_name
        )

        del self._agents[agent_name]

        print(
            "[AgentBridge] "
            f"Unregistered agent: "
            f"{agent_name}"
        )

        return True

    # ---------------------------------------------------------
    # EXECUTE AGENT
    # ---------------------------------------------------------

    def execute_agent(
        self,
        agent_name: str,
        *args,
        **kwargs,
    ):

        if agent_name not in self._agents:

            return {
                "success": False,
                "error": (
                    f"Unknown agent: "
                    f"{agent_name}"
                )
            }

        try:

            result = self.worker_manager.execute(
                worker_name=agent_name,
                agent_name=agent_name,
                args=list(args),
                kwargs=kwargs,
            )

            return result

        except Exception as e:

            traceback.print_exc()

            return {
                "success": False,
                "error": str(e),
            }

    # ---------------------------------------------------------
    # EXISTS
    # ---------------------------------------------------------

    def agent_exists(
        self,
        agent_name: str,
    ):

        return (
            agent_name in self._agents
        )

    # ---------------------------------------------------------
    # LIST AGENTS
    # ---------------------------------------------------------

    def list_agents(self):

        return sorted(
            self._agents.keys()
        )

    # ---------------------------------------------------------
    # GET INFO
    # ---------------------------------------------------------

    def get_agent_info(
        self,
        agent_name: str,
    ):

        return self._agents.get(
            agent_name
        )

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def status(self):

        return {
            "registered_agents": len(
                self._agents
            ),
            "agents": self.list_agents(),
        }