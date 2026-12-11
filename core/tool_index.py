"""
Nexora AI OS — ToolIndex (L4)
Two responsibilities:
  1. Alias resolution — maps duplicate/variant tool names to one canonical name
  2. Metadata tracking — stores version, purpose, success/failure counts per tool

Persisted to: data/tool_index.json
"""

import json
import os
import time

INDEX_FILE = "data/tool_index.json"


class ToolIndex:

    def __init__(self, index_file: str = INDEX_FILE):
        self.index_file = index_file
        os.makedirs(os.path.dirname(index_file), exist_ok=True)
        self._data = self._load()

    # ======================
    # PERSIST
    # ======================
    def _load(self) -> dict:
        if os.path.exists(self.index_file):
            try:
                with open(self.index_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"tools": {}, "aliases": {}}

    def _save(self):
        try:
            with open(self.index_file, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
        except Exception as e:
            print(f"[ToolIndex] Save failed: {e}")

    # ======================
    # ALIAS RESOLUTION
    # Maps variant names → canonical name.
    #
    # Resolution order:
    #   1. Exact match in tools dict
    #   2. Exact match in aliases dict
    #   3. Token overlap similarity (e.g. "email_sender" ~ "send_email_tool")
    #   4. Returns original name if no match found
    # ======================
    def resolve(self, requested_name: str) -> str:
        name = requested_name.strip().lower().replace(" ", "_")

        # 1. Already a canonical name
        if name in self._data["tools"]:
            return name

        # 2. Known alias
        if name in self._data["aliases"]:
            canonical = self._data["aliases"][name]
            print(f"[ToolIndex] Alias resolved: '{name}' → '{canonical}'")
            return canonical

        # 3. Token overlap — find best match among existing canonical tools
        match = self._find_similar(name)
        if match:
            # Register this as an alias for future calls
            self._data["aliases"][name] = match
            self._save()
            print(f"[ToolIndex] Similarity match: '{name}' → '{match}'")
            return match

        # 4. No match — treat as new tool
        return name

    def _find_similar(self, name: str) -> str:
        """
        Find the closest canonical tool by token overlap.
        Returns canonical name if overlap >= 0.5, else empty string.
        """
        tokens = set(name.split("_"))
        best_match = ""
        best_score = 0.0

        for canonical in self._data["tools"]:
            canon_tokens = set(canonical.split("_"))
            overlap = len(tokens & canon_tokens)
            union = len(tokens | canon_tokens)
            score = overlap / union if union else 0
            if score > best_score and score >= 0.5:
                best_score = score
                best_match = canonical

        return best_match

    # ======================
    # REGISTER TOOL
    # Called when a new tool is successfully created.
    # ======================
    def register(self, tool_name: str, purpose: str, version: int = 1):
        if tool_name not in self._data["tools"]:
            self._data["tools"][tool_name] = {
                "purpose": purpose,
                "version": version,
                "success_count": 0,
                "failure_count": 0,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "last_used": None,
            }
            self._save()
            print(f"[ToolIndex] Registered: {tool_name} (v{version})")

    # ======================
    # UNREGISTER TOOL
    # Called on tool rollback or quarantine to prevent partial state.
    # ======================
    def unregister(self, tool_name: str) -> bool:
        name = tool_name.strip().lower().replace(" ", "_")
        removed = False
        if name in self._data.get("tools", {}):
            del self._data["tools"][name]
            removed = True
        aliases_to_remove = [k for k, v in self._data.get("aliases", {}).items() if v == name]
        for a in aliases_to_remove:
            del self._data["aliases"][a]
            removed = True
        if removed:
            self._save()
            print(f"[ToolIndex] Unregistered: {name}")
        return removed

    # ======================
    # RECORD EXECUTION RESULT
    # Called by ToolRegistry after every tool execution.
    # ======================
    def record_success(self, tool_name: str):
        tool = self._data["tools"].get(tool_name)
        if tool:
            tool["success_count"] += 1
            tool["last_used"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self._save()

    def record_failure(self, tool_name: str):
        tool = self._data["tools"].get(tool_name)
        if tool:
            tool["failure_count"] += 1
            tool["last_used"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self._save()

    # ======================
    # BUMP VERSION
    # Called when a tool is repaired and re-saved.
    # ======================
    def bump_version(self, tool_name: str):
        tool = self._data["tools"].get(tool_name)
        if tool:
            tool["version"] += 1
            self._save()
            print(f"[ToolIndex] Version bumped: {tool_name} v{tool['version']}")

    # ======================
    # READ METADATA
    # ======================
    def get_metadata(self, tool_name: str) -> dict:
        return self._data["tools"].get(tool_name, {})

    def list_tools(self) -> list:
        return sorted(self._data["tools"].keys())

    def summary(self) -> str:
        """Human-readable summary of all tracked tools."""
        if not self._data["tools"]:
            return "No tools registered."
        lines = []
        for name, meta in sorted(self._data["tools"].items()):
            lines.append(
                f"{name} (v{meta['version']}) — "
                f"✓{meta['success_count']} ✗{meta['failure_count']} — "
                f"{meta['purpose']}"
            )
        return "\n".join(lines)