from core.runtime.memory_runtime_bridge import (
    MemoryRuntimeBridge
)


class RuntimeMemorySync:

    def __init__(self):

        self.bridge = (
            MemoryRuntimeBridge()
        )

    # ---------------------------------------------------------
    # STORE AGENT RESULT
    # ---------------------------------------------------------

    def store_agent_result(
        self,
        runtime_id,
        category,
        result,
    ):

        return self.bridge.write_memory(
            runtime_id=runtime_id,
            category=category,
            content=result,
        )

    # ---------------------------------------------------------
    # GET MEMORIES
    # ---------------------------------------------------------

    def get_runtime_memories(
        self,
        runtime_id,
    ):

        return self.bridge.get_memories(
            runtime_id
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return self.bridge.summary()