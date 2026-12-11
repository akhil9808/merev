"""
Nexora AI OS — Memory (backward-compatibility shim)

All memory ownership is delegated to the canonical MemoryHub.
This file keeps existing import paths working unchanged.

Usage anywhere that imported Memory:
    from core.memory import Memory
    m = Memory()
    m.add_memory(category, key, value)
    m.auto_extract_memory(text)
    m.load_memory()
    m.save_memory(data)

Do NOT put new logic here. Add it to MemoryHub.
"""

from core.memory_hub import MemoryHub
from core.memory_shim_base import _MemoryShimBase


class Memory(_MemoryShimBase):
    """
    Drop-in replacement for the old Memory class.
    Backed by the canonical PersonalStore owned by MemoryHub.
    Accepts an optional MemoryHub so the singleton hub stays consistent.
    """

    def _get_store_from_hub(self, hub: MemoryHub):
        """Get the canonical PersonalStore from MemoryHub."""
        return hub._personal

    def _create_standalone_store(self):
        """
        Return the canonical personal store owned by MemoryHub.

        Memory is a compatibility shim and must not create
        independent personal-memory storage.
        """
        return MemoryHub()._personal

    def load_memory(self) -> dict:
        return self._store._load()

    def save_memory(self, data: dict):
        self._store._save(data)

    def add_memory(self, category: str, key: str, value):
        self._store.set(category, key, value)

    def auto_extract_memory(self, text: str):
        self._store.auto_extract(text)