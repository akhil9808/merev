import time
from typing import Any, Dict, Optional


class MemoryRuntimeBridge:

    def __init__(self):

        self._memory_records = []

    # ---------------------------------------------------------
    # WRITE MEMORY
    # ---------------------------------------------------------

    def write_memory(
        self,
        runtime_id: str,
        category: str,
        content: Any,
        metadata: Optional[dict] = None,
    ):

        record = {
            "runtime_id": runtime_id,
            "category": category,
            "content": content,
            "metadata": metadata or {},
            "timestamp": time.time(),
        }

        self._memory_records.append(
            record
        )

        print(
            "[MemoryRuntimeBridge] "
            f"Memory written from "
            f"{runtime_id}"
        )

        return record

    # ---------------------------------------------------------
    # GET MEMORIES
    # ---------------------------------------------------------

    def get_memories(
        self,
        runtime_id: Optional[str] = None,
    ):

        if runtime_id is None:

            return list(
                self._memory_records
            )

        return [
            item
            for item in self._memory_records
            if item["runtime_id"]
            == runtime_id
        ]

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):

        self._memory_records = []

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        return {
            "memory_records": len(
                self._memory_records
            )
        }