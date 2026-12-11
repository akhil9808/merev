"""
Nexora AI OS — RollbackRegistry
================================
Centralized rollback coordinator for file operations.

PROBLEM:
  FileOrganizer has its own FileOperationLog and rollback() method.
  SafeToolPipeline has its own backup/rollback pattern.
  They are completely separate — no unified rollback interface.

  If a user says "undo that" after a file was moved, AgentLoop needs
  to know WHICH rollback system to call and WHAT to pass it.
  Currently AgentLoop has no way to answer that question.

  Also: FileOperationLog stores operation_id as an MD5 hex string.
  The user will never know or type that. The AgentLoop can't pass it
  through the planning → tool execution path without a registry to look it up.

SOLUTION:
  A thin registry that:
    1. Tracks the most recent N file operations as (operation_id, summary) pairs
    2. Exposes rollback_last() and rollback_by_description() for AgentLoop
    3. Maps plain-language references ("the PDF I just moved") to operation IDs
    4. Bridges to FileOrganizer.rollback() without coupling AgentLoop to Organizer

  This does NOT replace FileOperationLog. It sits on top of it as a
  user-accessible interface layer.

INTEGRATION:
  AgentLoop._handle_file_intelligence() calls:
      registry.record_operation(op_id, src, dst, category)
  after every successful organize() call.

  When user says "undo", "rollback", "revert that file":
      ok, msg = registry.rollback_last(organizer)
"""

from config import get_data_dir
import json
import os
import time
from typing import Optional


_REGISTRY_PATH = os.path.join(
    str(get_data_dir()),
    "rollback_registry.json"
)
_MAX_ENTRIES = 50


class RollbackRegistry:
    """
    Session-aware rollback queue with plain-language lookup.
    Persisted so rollback survives session restarts.
    """

    def __init__(self, path: str = _REGISTRY_PATH):
        self._path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._entries: list = self._load()

    # ── Persistence ───────────────────────────────────────────────────────

    def _load(self) -> list:
        if not os.path.exists(self._path):
            return []
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _save(self):
        try:
            if len(self._entries) > _MAX_ENTRIES:
                self._entries = self._entries[-_MAX_ENTRIES:]
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._entries, f, indent=2)
        except Exception as e:
            print(f"[RollbackRegistry] Save failed: {e}")

    # ── Record ────────────────────────────────────────────────────────────

    def record_operation(
        self,
        operation_id: str,
        src_path: str,
        dst_path: str,
        category: str = "",
        title: str = "",
    ):
        """
        Record a completed file operation.
        Call this immediately after FileOrganizer.organize() succeeds.
        """
        entry = {
            "operation_id": operation_id,
            "src_path": src_path,
            "dst_path": dst_path,
            "src_name": os.path.basename(src_path),
            "dst_name": os.path.basename(dst_path),
            "category": category,
            "title": title,
            "moved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "rolled_back": False,
        }
        self._entries.append(entry)
        self._save()
        print(f"[RollbackRegistry] Recorded: {entry['src_name']} → {entry['dst_name']}")

    # ── Rollback ──────────────────────────────────────────────────────────

    def rollback_last(self, organizer) -> tuple:
        """
        Rollback the most recent non-rolled-back operation.
        organizer: FileOrganizer instance with .rollback(operation_id) method.
        Returns (success: bool, message: str).
        """
        candidates = [
            e for e in reversed(self._entries)
            if not e.get("rolled_back")
        ]
        if not candidates:
            return False, "No file operations to roll back."

        entry = candidates[0]
        op_id = entry["operation_id"]

        try:
            ok, msg = organizer.rollback(op_id)
        except Exception as e:
            return False, f"Rollback error: {e}"

        if ok:
            entry["rolled_back"] = True
            entry["rolled_back_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self._save()
            return True, (
                f"Rolled back: {entry['dst_name']} → {entry['src_path']}\n{msg}"
            )
        return False, msg

    def rollback_by_name(self, filename: str, organizer) -> tuple:
        """
        Rollback the most recent operation involving a file matching `filename`.
        Supports partial name matching: "report" matches "report_2025.pdf".
        """
        filename_lower = filename.lower()
        candidates = [
            e for e in reversed(self._entries)
            if not e.get("rolled_back")
            and (
                filename_lower in e.get("src_name", "").lower()
                or filename_lower in e.get("dst_name", "").lower()
                or filename_lower in e.get("title", "").lower()
            )
        ]
        if not candidates:
            return False, f"No recent file operations found matching: {filename!r}"

        entry = candidates[0]
        op_id = entry["operation_id"]

        try:
            ok, msg = organizer.rollback(op_id)
        except Exception as e:
            return False, f"Rollback error: {e}"

        if ok:
            entry["rolled_back"] = True
            entry["rolled_back_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self._save()
            return True, f"Rolled back: {entry['dst_name']} → {entry['src_path']}"
        return False, msg

    # ── Query ─────────────────────────────────────────────────────────────

    def list_recent(self, n: int = 5) -> list:
        return [e for e in reversed(self._entries) if not e.get("rolled_back")][:n]

    def summary(self, n: int = 5) -> str:
        recent = self.list_recent(n)
        if not recent:
            return "No recent file operations."
        lines = [f"Recent file moves ({len(recent)}):"]
        for e in recent:
            lines.append(
                f"  • {e['src_name']} → {e['dst_name']} "
                f"[{e['category']}] at {e['moved_at']}"
            )
        lines.append("\nTo undo: 'rollback last' or 'rollback <filename>'")
        return "\n".join(lines)

    def has_pending(self) -> bool:
        return any(not e.get("rolled_back") for e in self._entries)
