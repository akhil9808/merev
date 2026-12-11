from core.runtime.memory_runtime_bridge import (
    MemoryRuntimeBridge
)

print(
    "STARTING MEMORY BRIDGE TEST"
)

bridge = MemoryRuntimeBridge()

record = bridge.write_memory(
    runtime_id="runtime_001",
    category="research",
    content={
        "topic": "AI OS"
    },
)

print()
print("MEMORY WRITTEN")
print(record)

print()
print("ALL MEMORIES")
print(
    bridge.get_memories()
)

print()
print("SUMMARY")
print(
    bridge.summary()
)