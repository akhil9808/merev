from core.runtime.runtime_memory_sync import (
    RuntimeMemorySync
)

print(
    "STARTING MEMORY SYNC TEST"
)

sync = RuntimeMemorySync()

record = sync.store_agent_result(
    runtime_id="runtime_ai_001",
    category="research",
    result={
        "topic": "Nexora",
        "status": "completed",
    }
)

print()
print("STORED")
print(record)

print()
print("MEMORIES")
print(
    sync.get_runtime_memories(
        "runtime_ai_001"
    )
)

print()
print("SUMMARY")
print(sync.summary())