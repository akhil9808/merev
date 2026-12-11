from pprint import pprint

from core.kernel.kernel_runtime import (
    KernelRuntime
)


print(
    "STARTING UNIFIED KERNEL TEST"
)

runtime = (
    KernelRuntime()
)

runtime.register_dependency(
    "memory_engine",
    "MemoryEngineInstance"
)

runtime.register_dependency(
    "reasoning_engine",
    "ReasoningEngineInstance"
)

runtime.publish_event(

    "cognition_cycle",

    {
        "query":
            "improve autonomous cognition"
    }
)

runtime.state.increment_cycle()

runtime.state.set(
    "active_query",
    "improve autonomous cognition",
)

print()

pprint(
    runtime.status()
)