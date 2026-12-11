from core.runtime.agent_memory_router import (
    AgentMemoryRouter
)

print(
    "STARTING AGENT MEMORY ROUTER TEST"
)

router = AgentMemoryRouter()

record = router.route_memory(
    runtime_id="runtime_agent_001",
    agent_name="browser_agent",
    content={
        "page": "OpenAI",
        "summary": "AI research company",
    }
)

print()
print("ROUTED")
print(record)

print()
print("STATE")
print(
    router.get_runtime_state(
        "runtime_agent_001"
    )
)

print()
print("MEMORIES")
print(
    router.get_agent_memories(
        "runtime_agent_001"
    )
)

print()
print("SUMMARY")
print(
    router.summary()
)