"""
Nexora AI OS — MemoryHubAdapter
================================
Safe adapter layer between FileIntelligenceBridge and the real MemoryHub.

PROBLEM:
  The generated FileIntelligenceBridge calls MemoryHub methods that may not
  exist in the real runtime, or calls them with incompatible signatures:

    bridge calls:              real MemoryHub has:
    ─────────────────────────────────────────────────────
    memory_hub.store(text, meta)      ✓ exists
    memory_hub.get_personal(cat, key) ✓ exists
    memory_hub.set_personal(c, k, v)  ✓ exists
    memory_hub.get(key)               ✓ exists (generic state API)
    memory_hub.set(key, value)        ✓ exists (generic state API)
    memory_hub.recall(query)          ✓ exists

  But the real MemoryHub uses a class-level singleton guard (_initialized = False)
  that prevents re-initialization. If FileIntelligenceBridge instantiates
  MemoryHub() independently, the second call silently returns a half-init object.

  Also: MemoryHub._personal._load() is called directly by StateMapper —
  this bypasses the MemoryHub API and reads the JSON file directly,
  which races with MemoryHub's own write path (no locking in _PersonalStore._save).

SOLUTION:
  A thin adapter that:
    1. Accepts the existing MemoryHub instance passed from AgentLoop.__init__
    2. Wraps all calls in try/except with specific fallback behavior
    3. Exposes a clean interface for FileIntelligence without touching internals
    4. Provides file-specific methods that map to real MemoryHub APIs
    5. Prevents direct _personal._load() access from StateMapper

INTEGRATION:
  In FileIntelligenceBridge.__init__(), replace:
      self._memory_hub = memory_hub   # raw MemoryHub

  With:
      from core.file_intelligence.memory_hub_adapter import MemoryHubAdapter
      self._memory_hub = MemoryHubAdapter(memory_hub)   # safe wrapper

  Pass the SAME MemoryHub instance that AgentLoop already holds:
      bridge = FileIntelligenceBridge(memory_hub=agent_loop.memory_hub)
"""

import time
from typing import Any, Optional


class MemoryHubAdapter:
    """
    Safe, non-initializing adapter over the existing MemoryHub instance.

    All methods are exception-isolated — file intelligence failures
    never propagate into the MemoryHub or AgentLoop.
    """

    def __init__(self, real_hub=None):
        """
        real_hub: the MemoryHub instance from AgentLoop.memory_hub.
                  If None, all operations become silent no-ops.
        """
        self._hub = real_hub
        self._available = real_hub is not None
        if not self._available:
            print("[MemoryHubAdapter] No MemoryHub provided — file memory disabled")

    # ── Knowledge API ─────────────────────────────────────────────────

    def store(self, text: str, metadata: dict = None) -> bool:
        """Store text in vector memory. Returns True on success."""
        if not self._available or not text:
            return False
        try:
            self._hub.store(text, metadata or {})
            return True
        except Exception as e:
            print(f"[MemoryHubAdapter] store failed: {e}")
            return False

    def recall(self, query: str) -> str:
        """Recall knowledge matching query. Returns empty string on failure."""
        if not self._available:
            return ""
        try:
            result = self._hub.recall(query)
            return result or ""
        except Exception as e:
            print(f"[MemoryHubAdapter] recall failed: {e}")
            return ""

    # ── Personal API ─────────────────────────────────────────────────

    def get_personal(self, category: str, key: str = None) -> Any:
        """Get personal memory value. Returns None on failure."""
        if not self._available:
            return None
        try:
            return self._hub.get_personal(category, key)
        except Exception as e:
            print(f"[MemoryHubAdapter] get_personal failed: {e}")
            return None

    def set_personal(self, category: str, key: str, value: Any) -> bool:
        """Set personal memory value. Returns True on success."""
        if not self._available:
            return False
        try:
            self._hub.set_personal(category, key, value)
            return True
        except Exception as e:
            print(f"[MemoryHubAdapter] set_personal failed: {e}")
            return False

    # ── Generic state API ─────────────────────────────────────────────

    def get(self, key: str) -> Any:
        """Generic state get. Returns None on failure."""
        if not self._available:
            return None
        try:
            return self._hub.get(key)
        except Exception as e:
            print(f"[MemoryHubAdapter] get failed: {e}")
            return None

    def set(self, key: str, value: Any) -> bool:
        """Generic state set. Returns True on success."""
        if not self._available:
            return False
        try:
            self._hub.set(key, value)
            return True
        except Exception as e:
            print(f"[MemoryHubAdapter] set failed: {e}")
            return False

    # ── File-specific convenience methods ─────────────────────────────
    # These map to real MemoryHub APIs without touching internals.

    def get_active_project(self) -> str:
        """Read current_project from personal memory. Safe fallback: ''."""
        result = self.get_personal("projects", "current_project")
        return str(result) if result else ""

    def store_file_analysis(self, title: str, summary: str, file_path: str, category: str) -> bool:
        """
        Store a file analysis summary in vector memory for semantic recall.
        Maps to MemoryHub.store() which already exists.
        """
        if not title or not summary:
            return False
        text = f"{title}: {summary}"
        return self.store(text, {
            "type": "file",
            "file_path": file_path,
            "category": category,
            "stored_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        })

    # ── Safe personal data reader (replaces direct _personal._load()) ─

    def read_personal_safe(self, category: str) -> dict:
        """
        Read an entire personal category without touching _PersonalStore internals.
        Replaces direct _personal._load() calls in StateMapper.
        """
        result = self.get_personal(category)
        if isinstance(result, dict):
            return result
        return {}

    # ── Passthrough check ─────────────────────────────────────────────

    def is_available(self) -> bool:
        return self._available

    def __repr__(self):
        status = "connected" if self._available else "disconnected"
        return f"<MemoryHubAdapter {status}>"
