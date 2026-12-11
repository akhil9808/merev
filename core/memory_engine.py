"""
Nexora AI OS — MemoryEngine (backward-compatibility shim)

All memory ownership is delegated to the canonical MemoryHub.
This file keeps existing import paths working unchanged:

    from core.memory_engine import MemoryEngine
    me = MemoryEngine()
    me.store(text, metadata)
    me.retrieve(query)

AgentLoop does: self.memory = _load_memory_engine() then self.memory.store(...)
That call site is unchanged.

Do NOT put new logic here. Add it to MemoryHub.
"""

from core.memory_hub import MemoryHub
from core.memory_shim_base import _MemoryShimBase


class MemoryEngine(_MemoryShimBase):
    """
    Drop-in replacement for the old MemoryEngine.
    Backed by the canonical VectorStore owned by MemoryHub.
    Accepts an optional MemoryHub so the singleton hub stays consistent.
    """

    def _get_store_from_hub(self, hub: MemoryHub):
        """Get the VectorStore from MemoryHub."""
        return hub._vector

    def _create_standalone_store(self):
        """
        Return the canonical vector store owned by MemoryHub.

        MemoryEngine is a compatibility shim and must not create
        independent memory storage.
        """
        return MemoryHub()._vector

    def store(self, text: str, metadata: dict = None):
        self._store.store(text, metadata)

    def retrieve(self, query: str) -> str:
        return self._store.retrieve(query)