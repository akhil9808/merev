"""
MEREV Specialist Intelligence — Specialist Registry & Contracts.

Part of Phase 2 Deliverable:
Defines specialist contracts, capability-based tool filtering, permission
boundaries, and health checks for specialist agents (including REA).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class SpecialistRisk(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class SpecialistContract:
    specialist_id: str
    display_name: str
    domain: str
    description: str
    required_capability: str
    mcp_server_name: Optional[str] = None
    risk_level: SpecialistRisk = SpecialistRisk.MEDIUM
    default_enabled: bool = False
    is_enabled: bool = False
    execution_timeout_s: float = 30.0
    capability_slices: Dict[str, List[str]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "specialist_id": self.specialist_id,
            "display_name": self.display_name,
            "domain": self.domain,
            "description": self.description,
            "required_capability": self.required_capability,
            "mcp_server_name": self.mcp_server_name,
            "risk_level": self.risk_level.value,
            "default_enabled": self.default_enabled,
            "is_enabled": self.is_enabled,
            "execution_timeout_s": self.execution_timeout_s,
            "capability_slices": self.capability_slices,
        }


class SpecialistRegistry:
    """
    Central registry for MEREV specialist agents.
    Enforces that REA is optional, disabled by default, and isolated behind MCP.
    """

    def __init__(self, mcp_config_path: Path | str = "config/mcp_servers.json"):
        self.mcp_config_path = Path(mcp_config_path)
        self._specialists: Dict[str, SpecialistContract] = {}
        self._register_default_specialists()
        self._sync_with_mcp_config()

    def _register_default_specialists(self) -> None:
        # 1. REA Reverse Engineering Specialist
        self._specialists["rea"] = SpecialistContract(
            specialist_id="rea",
            display_name="REA Reverse Engineering Specialist",
            domain="binary_analysis",
            description="Deep binary inspection, disassembly, native function analysis, and symbol demangling.",
            required_capability="rea_binary_inspect",
            mcp_server_name="rea",
            risk_level=SpecialistRisk.HIGH,
            default_enabled=False,
            is_enabled=False,
            execution_timeout_s=30.0,
            capability_slices={
                "binary_inspection": [
                    "inspect_native_load_image",
                    "inspect_native_data_type",
                    "current_document",
                    "open_binary",
                ],
                "disassembly": [
                    "inspect_native_instruction",
                    "resolve_native_call_targets",
                    "current_procedure",
                ],
                "symbols_and_strings": [
                    "address_name",
                    "comment",
                    "demangle_swift",
                ],
            },
        )

        # 2. Local Code Auditor Specialist (Native)
        self._specialists["code_auditor"] = SpecialistContract(
            specialist_id="code_auditor",
            display_name="Local Code & Architecture Auditor",
            domain="codebase_analysis",
            description="Analyzes local repository code, circular dependencies, and syntax trees.",
            required_capability="code_audit",
            mcp_server_name=None,
            risk_level=SpecialistRisk.LOW,
            default_enabled=True,
            is_enabled=True,
            execution_timeout_s=15.0,
            capability_slices={
                "ast_inspection": ["directory_reader", "file_tool"],
            },
        )

        # 3. Autonomous Research Specialist (Native)
        self._specialists["researcher"] = SpecialistContract(
            specialist_id="researcher",
            display_name="Autonomous Research Specialist",
            domain="evidence_investigation",
            description="Multi-source claim investigation, subquestion generation, and structured report synthesis.",
            required_capability="autonomous_research",
            mcp_server_name=None,
            risk_level=SpecialistRisk.LOW,
            default_enabled=True,
            is_enabled=True,
            execution_timeout_s=45.0,
            capability_slices={
                "evidence_search": ["web_search", "memory_hub"],
            },
        )

    def _sync_with_mcp_config(self) -> None:
        """Reads MCP configuration to verify if external specialists are explicitly enabled."""
        if not self.mcp_config_path.exists():
            return
        try:
            with open(self.mcp_config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                mcp_servers = config.get("mcp_servers", {})
                for spec in self._specialists.values():
                    if spec.mcp_server_name and spec.mcp_server_name in mcp_servers:
                        spec.is_enabled = bool(mcp_servers[spec.mcp_server_name].get("enabled", False))
        except Exception:
            pass

    def get_specialist(self, specialist_id: str) -> Optional[SpecialistContract]:
        return self._specialists.get(specialist_id)

    def list_specialists(self) -> List[SpecialistContract]:
        return list(self._specialists.values())

    def check_availability(self, specialist_id: str) -> tuple[bool, str]:
        """Verifies if a specialist is permitted and enabled for execution."""
        spec = self._specialists.get(specialist_id)
        if not spec:
            return False, f"Specialist '{specialist_id}' is not registered."
        if not spec.is_enabled:
            p_str = str(self.mcp_config_path).replace("\\", "/")
            return False, (
                f"Specialist '{spec.display_name}' is currently DISABLED by configuration policy. "
                f"To use this specialist, set 'enabled: true' in '{p_str}'."
            )
        return True, "Specialist is available and permitted."

    def get_tools_for_capability(self, specialist_id: str, capability_slice: str) -> List[str]:
        """Returns the bounded subset of tools for a capability slice, preventing context saturation."""
        spec = self._specialists.get(specialist_id)
        if not spec:
            return []
        return spec.capability_slices.get(capability_slice, [])

    def discover_by_capability(self, capability: str, *, only_enabled: bool = True) -> List[SpecialistContract]:
        """Discover registered specialists matching a required capability or slice."""
        cap_lower = (capability or "").strip().lower()
        if not cap_lower:
            return []
        matches: List[SpecialistContract] = []
        for spec in self._specialists.values():
            if only_enabled and not spec.is_enabled:
                continue
            if spec.required_capability.lower() == cap_lower or cap_lower in {
                s.lower() for s in spec.capability_slices.keys()
            }:
                matches.append(spec)
        return matches

    def sync_to_capability_registry(self, capability_registry: Any) -> int:
        """Register enabled specialist capabilities into the canonical CapabilityRegistry."""
        if capability_registry is None or not hasattr(capability_registry, "register_capability"):
            return 0
        from core.capabilities.registry import CapabilitySchema

        registered = 0
        for spec in self._specialists.values():
            if not spec.is_enabled:
                continue
            try:
                capability_registry.register_capability(
                    CapabilitySchema(
                        capability_type=spec.required_capability,
                        input_schema={"type": "object"},
                        output_schema={"type": "object"},
                        metadata={
                            "specialist_id": spec.specialist_id,
                            "domain": spec.domain,
                            "risk_level": spec.risk_level.value,
                        },
                    )
                )
                registered += 1
            except Exception:
                pass
        return registered

    def delegate_to_specialist(
        self,
        specialist_id: str,
        handler: Any,
        *,
        visited_agents: Optional[set[str]] = None,
        max_depth: int = 4,
    ) -> Dict[str, Any]:
        """
        Execute a bounded specialist delegation with explicit circular-delegation protection.
        """
        visited = set(visited_agents or set())
        if specialist_id in visited:
            return {
                "status": "rejected",
                "success": False,
                "specialist_id": specialist_id,
                "reason": "circular_delegation_detected",
                "message": f"Circular delegation blocked for specialist '{specialist_id}'.",
            }
        if len(visited) >= max(1, int(max_depth)):
            return {
                "status": "rejected",
                "success": False,
                "specialist_id": specialist_id,
                "reason": "delegation_depth_exceeded",
                "message": f"Delegation depth limit ({max_depth}) exceeded.",
            }
        available, reason = self.check_availability(specialist_id)
        if not available:
            return {
                "status": "unavailable",
                "success": False,
                "specialist_id": specialist_id,
                "reason": "specialist_unavailable",
                "message": reason,
            }
        next_visited = visited | {specialist_id}
        try:
            result = handler(next_visited)
            if isinstance(result, dict):
                return {
                    "status": result.get("status", "completed"),
                    "success": bool(result.get("success", True)),
                    "specialist_id": specialist_id,
                    **{k: v for k, v in result.items() if k not in ("status", "success", "specialist_id")},
                }
            return {
                "status": "completed",
                "success": True,
                "specialist_id": specialist_id,
                "data": result,
            }
        except Exception as exc:
            return {
                "status": "failed",
                "success": False,
                "specialist_id": specialist_id,
                "reason": type(exc).__name__,
                "message": str(exc),
            }
