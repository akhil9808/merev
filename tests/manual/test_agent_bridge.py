from core.runtime.agent_bridge import (
    AgentBridge
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.worker_manager import (
    WorkerManager
)


def sample_agent(runtime):

    return {
        "message": "hello from agent"
    }


print(
    "STARTING AGENT BRIDGE TEST"
)

kernel = RuntimeKernel()

kernel.boot()

manager = WorkerManager(kernel)

bridge = AgentBridge(
    kernel,
    manager,
)

bridge.register_agent(
    "sample_agent",
    sample_agent,
)

print()
print("REGISTERED")
print(
    bridge.list_agents()
)

result = bridge.execute_agent(
    "sample_agent"
)

print()
print("EXECUTION RESULT")
print(result)

print()
print("STATUS")
print(
    bridge.status()
)