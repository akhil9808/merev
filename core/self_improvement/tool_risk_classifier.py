from __future__ import annotations

import ast
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence


class ToolRiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True)
class ToolRiskAssessment:
    """Structured assessment of risk for an autonomous tool implementation."""
    risk_level: ToolRiskLevel
    reasons: tuple[str, ...]
    detected_capabilities: tuple[str, ...]
    is_safe_for_rehearsal: bool
    is_auto_promotable: bool
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_level": self.risk_level.value,
            "reasons": list(self.reasons),
            "detected_capabilities": list(self.detected_capabilities),
            "is_safe_for_rehearsal": self.is_safe_for_rehearsal,
            "is_auto_promotable": self.is_auto_promotable,
            "metadata": dict(self.metadata),
        }


class ToolRiskClassifier:
    """
    Classifies tool risk according to actual capabilities, imports, and syntax.

    Fail-closed model: Any ambiguous, unparseable, or hazardous code
    is classified as elevated risk (HIGH or CRITICAL).
    """

    # Imports that immediately trigger CRITICAL risk (forbidden outright)
    CRITICAL_IMPORTS = frozenset({
        "subprocess",
        "ctypes",
        "winreg",
        "msvcrt",
        "multiprocessing",
        "threading",
        "pty",
        "posix",
    })

    # Calls that trigger CRITICAL risk
    CRITICAL_CALLS = frozenset({
        "system",
        "popen",
        "spawn",
        "fork",
        "exec",
        "eval",
        "__import__",
        "import_module",
    })

    # Network imports / calls trigger HIGH risk
    NETWORK_IMPORTS = frozenset({
        "socket",
        "http",
        "urllib",
        "requests",
        "httpx",
        "aiohttp",
        "ssl",
        "ftplib",
        "smtplib",
    })

    # Filesystem / environment imports trigger MEDIUM or HIGH risk
    FILESYSTEM_WRITE_CALLS = frozenset({
        "write_text",
        "write_bytes",
        "mkdir",
        "rmdir",
        "unlink",
        "remove",
        "rename",
        "replace",
        "copy",
        "copy2",
        "copytree",
        "move",
        "rmtree",
    })

    ENV_ACCESS_CALLS = frozenset({
        "getenv",
        "environ",
    })

    @classmethod
    def classify(
        cls,
        code: str,
        proposal_metadata: dict[str, Any] | None = None,
    ) -> ToolRiskAssessment:
        """
        Analyze code and metadata to produce a ToolRiskAssessment.
        Fails closed on any parse error or ambiguous construct.
        """
        metadata = proposal_metadata or {}
        reasons: list[str] = []
        capabilities: set[str] = set()

        if not code or not isinstance(code, str) or not code.strip():
            return ToolRiskAssessment(
                risk_level=ToolRiskLevel.CRITICAL,
                reasons=("empty_or_invalid_code",),
                detected_capabilities=(),
                is_safe_for_rehearsal=False,
                is_auto_promotable=False,
            )

        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return ToolRiskAssessment(
                risk_level=ToolRiskLevel.CRITICAL,
                reasons=(f"syntax_error: {e}",),
                detected_capabilities=(),
                is_safe_for_rehearsal=False,
                is_auto_promotable=False,
            )

        # Inspect proposal metadata for declared capability risks
        gap_type = str(metadata.get("gap_type", "")).lower()
        target_cap = str(metadata.get("target_capability", "")).lower()
        tool_desc = str(metadata.get("tool_description", "")).lower()

        for hazard_word, cap_name in [
            ("network", "network_access"),
            ("http", "network_access"),
            ("download", "network_access"),
            ("file_write", "filesystem_write"),
            ("delete", "filesystem_destructive"),
            ("remove", "filesystem_destructive"),
            ("shell", "command_execution"),
            ("command", "command_execution"),
            ("secret", "credential_access"),
            ("credential", "credential_access"),
        ]:
            if hazard_word in gap_type or hazard_word in target_cap or hazard_word in tool_desc:
                capabilities.add(cap_name)
                reasons.append(f"metadata_declares_{cap_name}")

        # AST Inspection
        has_critical = False
        has_network = False
        has_fs_write = False
        has_fs_read = False
        has_env_access = False

        for node in ast.walk(tree):
            # Check imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in cls.CRITICAL_IMPORTS:
                        has_critical = True
                        capabilities.add("process_control")
                        reasons.append(f"critical_import:{alias.name}")
                    elif root_mod in cls.NETWORK_IMPORTS:
                        has_network = True
                        capabilities.add("network_access")
                        reasons.append(f"network_import:{alias.name}")
                    elif root_mod in ("os", "sys", "shutil"):
                        capabilities.add("system_module_import")
                        reasons.append(f"system_import:{alias.name}")

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root_mod = node.module.split(".")[0]
                    if root_mod in cls.CRITICAL_IMPORTS:
                        has_critical = True
                        capabilities.add("process_control")
                        reasons.append(f"critical_from_import:{node.module}")
                    elif root_mod in cls.NETWORK_IMPORTS:
                        has_network = True
                        capabilities.add("network_access")
                        reasons.append(f"network_from_import:{node.module}")
                    elif root_mod in ("os", "sys", "shutil"):
                        capabilities.add("system_module_import")
                        reasons.append(f"system_from_import:{node.module}")

            # Check calls
            elif isinstance(node, ast.Call):
                func_name = ""
                if isinstance(node.func, ast.Name):
                    func_name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    func_name = node.func.attr

                if func_name in cls.CRITICAL_CALLS:
                    has_critical = True
                    capabilities.add("dynamic_execution")
                    reasons.append(f"critical_call:{func_name}")

                if func_name in cls.NETWORK_IMPORTS:
                    has_network = True
                    capabilities.add("network_access")
                    reasons.append(f"network_call:{func_name}")

                if func_name in cls.FILESYSTEM_WRITE_CALLS:
                    has_fs_write = True
                    capabilities.add("filesystem_write")
                    reasons.append(f"filesystem_write_call:{func_name}")

                if func_name in cls.ENV_ACCESS_CALLS:
                    has_env_access = True
                    capabilities.add("env_access")
                    reasons.append(f"env_access_call:{func_name}")

                if func_name == "open":
                    # Check open mode if passed
                    is_write = False
                    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                        mode = str(node.args[1].value)
                        if any(c in mode for c in ("w", "a", "+", "x")):
                            is_write = True
                    if any(kw.arg == "mode" and isinstance(kw.value, ast.Constant) and any(c in str(kw.value.value) for c in ("w", "a", "+", "x")) for kw in node.keywords):
                        is_write = True

                    if is_write:
                        has_fs_write = True
                        capabilities.add("filesystem_write")
                        reasons.append("open_write_mode")
                    else:
                        has_fs_read = True
                        capabilities.add("filesystem_read")

        # Determine Risk Level
        if has_critical or "command_execution" in capabilities or "credential_access" in capabilities:
            risk_level = ToolRiskLevel.CRITICAL
            is_safe_rehearsal = False
            is_auto_promotable = False
        elif has_network or has_fs_write or has_env_access or "filesystem_destructive" in capabilities:
            risk_level = ToolRiskLevel.HIGH
            is_safe_rehearsal = True
            is_auto_promotable = False
        elif has_fs_read:
            risk_level = ToolRiskLevel.MEDIUM
            is_safe_rehearsal = True
            is_auto_promotable = False
        else:
            # Pure computation, string manipulation, formatting, parsing
            risk_level = ToolRiskLevel.LOW
            is_safe_rehearsal = True
            is_auto_promotable = True
            if not reasons:
                reasons.append("pure_computation_or_transformation")

        return ToolRiskAssessment(
            risk_level=risk_level,
            reasons=tuple(reasons),
            detected_capabilities=tuple(sorted(capabilities)),
            is_safe_for_rehearsal=is_safe_rehearsal,
            is_auto_promotable=is_auto_promotable,
            metadata=metadata,
        )
