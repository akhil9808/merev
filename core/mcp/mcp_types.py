"""
MEREV AI OS — Model Context Protocol (MCP) Types and Data Contracts.

Defines protocol enums, configuration schemas, tool definitions, execution results,
and input argument sanitization utilities for the local MCP Bridge.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


class MCPTransportType(str, Enum):
    STDIO = "stdio"


class MCPServerStatus(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    READY = "ready"
    ERROR = "error"
    CRASHED = "crashed"


# Sensitive keys redacted from audit logs
SENSITIVE_KEY_PATTERNS = (
    re.compile(r"password", re.IGNORECASE),
    re.compile(r"secret", re.IGNORECASE),
    re.compile(r"token", re.IGNORECASE),
    re.compile(r"credential", re.IGNORECASE),
    re.compile(r"api[_-]?key", re.IGNORECASE),
    re.compile(r"auth", re.IGNORECASE),
    re.compile(r"private[_-]?key", re.IGNORECASE),
)


def sanitize_payload_for_audit(data: Any, max_string_len: int = 256) -> Any:
    """
    Recursively sanitize input arguments or results for audit logging.
    Redacts sensitive key-values and truncates overly long strings to prevent log bloat.
    """
    if isinstance(data, dict):
        sanitized = {}
        for k, v in data.items():
            key_str = str(k)
            if any(pat.search(key_str) for pat in SENSITIVE_KEY_PATTERNS):
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = sanitize_payload_for_audit(v, max_string_len)
        return sanitized
    elif isinstance(data, (list, tuple)):
        return [sanitize_payload_for_audit(item, max_string_len) for item in data]
    elif isinstance(data, str):
        if len(data) > max_string_len:
            return data[:max_string_len] + f"... [truncated {len(data) - max_string_len} chars]"
        return data
    else:
        return data


@dataclass(frozen=True)
class MCPServerConfig:
    """
    Declarative configuration for a local STDIO MCP server.
    All permissions and capabilities are derived from local configuration, NEVER the server.
    """
    server_id: str
    command: str
    args: Tuple[str, ...] = field(default_factory=tuple)
    env: Dict[str, str] = field(default_factory=dict)
    cwd: Optional[str] = None
    enabled: bool = False               # MUST be disabled by default
    auto_start: bool = False            # Start on backend startup if enabled
    timeout_seconds: float = 30.0       # Per-call timeout
    required_capability: str = "mcp_execute"  # MEREV capability required to call this server
    allowed_directories: Tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, server_id: str, data: Mapping[str, Any]) -> MCPServerConfig:
        raw_args = data.get("args", [])
        if isinstance(raw_args, (list, tuple)):
            args_tuple = tuple(str(a) for a in raw_args)
        else:
            args_tuple = ()

        raw_dirs = data.get("allowed_directories", [])
        if isinstance(raw_dirs, (list, tuple)):
            dirs_tuple = tuple(str(d) for d in raw_dirs)
        else:
            dirs_tuple = ()

        raw_env = data.get("env", {})
        env_dict = {str(k): str(v) for k, v in raw_env.items()} if isinstance(raw_env, dict) else {}

        return cls(
            server_id=str(server_id).strip().lower(),
            command=str(data.get("command", "")).strip(),
            args=args_tuple,
            env=env_dict,
            cwd=str(data["cwd"]) if data.get("cwd") else None,
            enabled=bool(data.get("enabled", False)),
            auto_start=bool(data.get("auto_start", False)),
            timeout_seconds=float(data.get("timeout_seconds", 30.0)),
            required_capability=str(data.get("required_capability", "mcp_execute")).strip().lower(),
            allowed_directories=dirs_tuple,
        )


@dataclass(frozen=True)
class MCPToolDefinition:
    """
    Metadata describing an individual tool discovered from an MCP server.
    """
    server_id: str
    name: str                       # Native name from MCP server (e.g. "echo")
    namespaced_name: str            # MEREV namespaced name (e.g. "mcp__mock__echo")
    description: str
    input_schema: Dict[str, Any]    # JSON Schema parameter contract
    required_capability: str        # Governed capability from local server config


@dataclass(frozen=True)
class MCPExecutionResult:
    """
    Execution outcome of an MCP tool invocation.
    """
    success: bool
    data: Any
    error_message: Optional[str] = None
    latency_ms: float = 0.0
    is_transient: bool = False
    server_id: str = ""
    tool_name: str = ""

    def to_dict(self) -> Dict[str, Any]:
        if self.success:
            return {
                "status": "success",
                "data": self.data,
                "latency_ms": round(self.latency_ms, 2),
            }
        else:
            return {
                "status": "error",
                "data": self.error_message or "Unknown MCP execution error",
                "is_transient": self.is_transient,
                "latency_ms": round(self.latency_ms, 2),
            }
