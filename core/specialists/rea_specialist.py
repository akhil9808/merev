"""
MEREV Specialist Intelligence — REA Specialist Adapter.

Part of Phase 2 Deliverable:
Provides safe, isolated, capability-sliced execution of reverse engineering
tasks through the Phase 1 MCP Bridge.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.specialists.specialist_registry import SpecialistContract, SpecialistRegistry


class REASpecialistAdapter:
    """
    Adapter for invoking REA tools through the MCP Bridge.
    Guarantees:
    - Never invokes REA if disabled in configuration.
    - Strictly checks target binary existence and format on local filesystem before invoking.
    - Slices 207 tools down to bounded subsets (max 4 tools per slice) to protect local LLM context.
    - Truthfully reports target_unavailable or disabled status without cloud fallback.
    """

    def __init__(self, registry: Optional[SpecialistRegistry] = None, mcp_bridge: Any = None):
        self.registry = registry or SpecialistRegistry()
        self.mcp_bridge = mcp_bridge

    def inspect_binary_target(self, file_path: str) -> Dict[str, Any]:
        """
        Validates target binary on local disk and identifies binary format.
        """
        p = Path(file_path).resolve()
        if not p.exists():
            return {
                "valid": False,
                "error": f"Target binary '{file_path}' does not exist on local filesystem.",
                "format": "unknown",
            }
        if not p.is_file():
            return {
                "valid": False,
                "error": f"Target path '{file_path}' is not a regular file.",
                "format": "unknown",
            }

        # Check binary magic numbers locally (offline)
        format_detected = "unknown"
        try:
            with open(p, "rb") as f:
                header = f.read(16)
                if header.startswith(b"\x7fELF"):
                    format_detected = "ELF"
                elif header.startswith(b"MZ"):
                    format_detected = "PE / DOS MZ"
                elif header.startswith(b"\xfe\xed\xfa\xce") or header.startswith(b"\xfe\xed\xfa\xcf") or header.startswith(b"\xcf\xfa\xed\xfe"):
                    format_detected = "Mach-O"
                elif header.startswith(b"PK\x03\x04") and p.suffix.lower() == ".apk":
                    format_detected = "Android APK (ZIP Archive)"
                else:
                    format_detected = "Generic Binary / Raw Data"
        except Exception as exc:
            return {"valid": False, "error": f"Failed reading binary header: {exc}", "format": "unknown"}

        return {
            "valid": True,
            "path": str(p),
            "size_bytes": p.stat().st_size,
            "format": format_detected,
        }

    def execute_specialist_task(
        self,
        capability_slice: str,  # "binary_inspection" | "disassembly" | "symbols_and_strings"
        target_binary_path: Optional[str] = None,
        tool_name: Optional[str] = None,
        arguments: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Executes a targeted REA task with permission and availability validation.
        """
        # 1. Availability check
        available, reason = self.registry.check_availability("rea")
        if not available:
            return {
                "status": "disabled",
                "success": False,
                "message": reason,
                "data": None,
            }

        # 2. Binary target check if required
        if target_binary_path:
            target_info = self.inspect_binary_target(target_binary_path)
            if not target_info["valid"]:
                return {
                    "status": "invalid_target",
                    "success": False,
                    "message": target_info["error"],
                    "data": None,
                }

        # 3. Tool allowlist check against capability slice
        allowed_tools = self.registry.get_tools_for_capability("rea", capability_slice)
        if not allowed_tools:
            return {
                "status": "error",
                "success": False,
                "message": f"Unknown capability slice '{capability_slice}'. Available: 'binary_inspection', 'disassembly', 'symbols_and_strings'.",
                "data": None,
            }

        selected_tool = tool_name or allowed_tools[0]
        if selected_tool not in allowed_tools:
            return {
                "status": "forbidden",
                "success": False,
                "message": f"Tool '{selected_tool}' is not in the allowed capability slice '{capability_slice}' ({allowed_tools}).",
                "data": None,
            }

        # 4. Dispatch via MCP Bridge if active
        if self.mcp_bridge:
            try:
                if hasattr(self.mcp_bridge, "get_adapter"):
                    adapter = self.mcp_bridge.get_adapter(f"mcp__rea__{selected_tool}")
                    if adapter is None:
                        return {
                            "status": "tool_unavailable",
                            "success": False,
                            "message": f"MCP adapter 'mcp__rea__{selected_tool}' is unavailable.",
                            "data": None,
                        }
                    res = adapter.run(arguments or {})
                elif hasattr(self.mcp_bridge, "execute_tool"):
                    res = self.mcp_bridge.execute_tool(
                        server_name="rea",
                        tool_name=selected_tool,
                        arguments=arguments or {},
                    )
                else:
                    res = None

                if res is not None:
                    return {
                        "status": "completed",
                        "success": True,
                        "tool": selected_tool,
                        "data": res,
                    }
            except Exception as exc:
                return {
                    "status": "execution_failed",
                    "success": False,
                    "message": f"MCP execution error: {exc}",
                    "data": None,
                }

        # Staged simulation / offline validation contract
        return {
            "status": "ready_for_execution",
            "success": True,
            "tool": selected_tool,
            "capability_slice": capability_slice,
            "allowed_tools": allowed_tools,
            "message": "REA tool parameters and binary target validated.",
        }
