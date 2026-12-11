from core.cognition.memory_orchestrator import (
    MemoryOrchestrator
)

from core.cognition.cognitive_state import (
    CognitiveState
)


print(
    "STARTING MEMORY ORCHESTRATOR TEST"
)

orchestrator = (
    MemoryOrchestrator()
)

# ---------------------------------------------------------
# BUILD CONTEXT
# ---------------------------------------------------------

context = orchestrator.build_context(
    "Research AI planning systems"
)

print()
print("CONTEXT")
print(context)

# ---------------------------------------------------------
# STORE EXECUTION RESULT
# ---------------------------------------------------------

state = CognitiveState(
    user_input=(
        "Research AI planning systems"
    )
)

state.goal = (
    "Research planning systems"
)

state.intent = "research"

state.success = True

state.reflection_output = {
    "quality": "good"
}

state.execution_results = [
    {
        "worker": "research_worker",
        "status": "completed"
    }
]

memory = (
    orchestrator
    .store_execution_result(
        state
    )
)

print()
print("MEMORY ENTRY")
print(memory)

print()
print("MEMORY UPDATES")
print(state.memory_updates)

print()
print("SUMMARY")
print(
    orchestrator.summary()
)