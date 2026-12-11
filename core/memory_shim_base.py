"""
Nexora AI OS — Memory Shim Base
================================
Base class for backward-compatibility memory shims.

All legacy memory shims follow the same pattern:
- Accept an optional MemoryHub instance
- If hub is provided, delegate to hub's internal store
- If hub is None, create a standalone store instance

This base class eliminates code duplication while preserving
existing APIs and behavior.
"""

from abc import ABC, abstractmethod
from typing import Any, Optional

from core.memory_hub import MemoryHub


class _MemoryShimBase(ABC):
    """
    Abstract base class for memory shims.
    
    Provides the common initialization pattern for all legacy memory
    shims that delegate to MemoryHub internal stores.
    """
    
    def __init__(self, hub: Optional[MemoryHub] = None):
        """
        Initialize the shim with an optional MemoryHub instance.
        
        If hub is provided, delegates to the hub's internal store.
        If hub is None, creates a standalone store instance.
        
        Parameters
        ----------
        hub : Optional[MemoryHub]
            Optional MemoryHub instance for delegation.
        """
        if hub is not None:
            self._hub = hub
            self._store = self._get_store_from_hub(hub)
        else:
            self._hub = None
            self._store = self._create_standalone_store()
    
    @abstractmethod
    def _get_store_from_hub(self, hub: MemoryHub) -> Any:
        """
        Get the appropriate internal store from MemoryHub.
        
        Must be implemented by subclasses to return the specific
        store instance from the hub (e.g., hub._personal, hub._vector).
        
        Parameters
        ----------
        hub : MemoryHub
            The MemoryHub instance to extract the store from.
            
        Returns
        -------
        Any
            The internal store instance from the hub.
        """
        pass
    
    @abstractmethod
    def _create_standalone_store(self) -> Any:
        """
        Create a standalone store instance when no hub is provided.
        
        Must be implemented by subclasses to create the appropriate
        store instance with default configuration.
        
        Returns
        -------
        Any
            A new standalone store instance.
        """
        pass
