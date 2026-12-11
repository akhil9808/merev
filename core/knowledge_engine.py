"""
Nexora AI OS â€” KnowledgeEngine (backward-compatibility shim)

All memory ownership is delegated to the canonical MemoryHub.
This file keeps existing import paths working unchanged:

    from core.knowledge_engine import KnowledgeEngine
    ke = KnowledgeEngine()
    ke.recall(query)
    ke.add_knowledge(entry)
    ke.summarize()

If a MemoryHub instance is passed at construction, it delegates to that hub.
Otherwise it resolves the canonical MemoryHub and delegates to its KnowledgeStore.

Do NOT put new logic here. Add it to MemoryHub.
"""

from core.memory_hub import MemoryHub, _KNOWLEDGE_PATH
from core.memory_shim_base import _MemoryShimBase


class KnowledgeEngine(_MemoryShimBase):
    """
    Drop-in replacement for the old KnowledgeEngine.
    Backed by the canonical KnowledgeStore owned by MemoryHub.
    Accepts an optional MemoryHub so the singleton hub stays consistent.
    """

    def __init__(self, file_path: str = _KNOWLEDGE_PATH, hub: MemoryHub = None):
        # Store file_path for standalone mode
        self._file_path = file_path
        # Call base class __init__ which handles hub delegation
        super().__init__(hub)

    def _get_store_from_hub(self, hub: MemoryHub):
        """Get the canonical KnowledgeStore from MemoryHub."""
        return hub._knowledge

    def _create_standalone_store(self):
        """
        Return the canonical knowledge store owned by MemoryHub.

        KnowledgeEngine is a compatibility shim and must not create
        independent memory storage.
        """
        return MemoryHub()._knowledge

    def add_knowledge(self, entry: dict):
        self._store.add(entry)

    def recall(self, query: str, limit: int | None = 10) -> str:
        return self._store.recall(query, limit=limit)


    def recall_records(
        self,
        query: str,
        min_confidence=0.7,
        limit: int | None = 10,
    ) -> list[dict]:
        """
        Identity-preserving compatibility API.

        Delegates directly to canonical Memory/Knowledge storage without
        changing ownership or persistence responsibilities.
        """
        return self._store.recall_records(
            query,
            min_confidence=min_confidence,
            limit=limit,
        )
    def summarize(self) -> str:
        return self._store.summarize()
