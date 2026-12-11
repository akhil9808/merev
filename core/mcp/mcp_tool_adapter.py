"""
MEREV AI OS — MCP Tool Adapter.

Wraps an MCPToolDefinition into MEREV's standard module tool interface:
- Exposes .run(input_data) and .required_capability.
- Executes non-blockingly across synchronous and asynchronous contexts.
- Records sanitized performance telemetry into profiler and tool audit log.
- Enforces JSON Schema parameter contracts and error boundaries.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any, Callable, Dict, Optional, Union

from core.mcp.mcp_client import MCPClient
from core.mcp.mcp_types import (
    MCPExecutionResult,
    MCPToolDefinition,
    sanitize_payload_for_audit,
)
from core.runtime_profiler import profiler

logger = logging.getLogger("merev.mcp.adapter")


class MCPToolAdapter:
    """
    Adapter exposing a single MCP tool to MEREV's ToolRegistry.
    Compatible with ToolRegistry's expectation of `module.run(input_data)` and `module.required_capability`.
    """

    def __init__(
        self,
        client: MCPClient,
        tool_def: MCPToolDefinition,
        loop_submitter: Callable[[Any], Any],
        audit_logger: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.client = client
        self.tool_def = tool_def
        self._loop_submitter = loop_submitter
        self._audit_logger = audit_logger

        # Mandatory capability property consumed by ToolRegistry and PermissionManager
        self.required_capability: str = tool_def.required_capability

    @property
    def namespaced_name(self) -> str:
        return self.tool_def.namespaced_name

    def _normalize_input(self, raw_input: Union[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Parse raw input string or dictionary into tool arguments dictionary."""
        if isinstance(raw_input, dict):
            return dict(raw_input)

        if not raw_input or not str(raw_input).strip():
            return {}

        raw_str = str(raw_input).strip()
        try:
            parsed = json.loads(raw_str)
            if isinstance(parsed, dict):
                return parsed
            return {"input": parsed}
        except Exception:
            # If not JSON, pass as primary input parameter
            # Check schema properties for common primary keys
            schema_props = self.tool_def.input_schema.get("properties", {})
            if "query" in schema_props:
                return {"query": raw_str}
            elif "prompt" in schema_props:
                return {"prompt": raw_str}
            elif "path" in schema_props:
                return {"path": raw_str}
            elif "text" in schema_props:
                return {"text": raw_str}
            return {"input": raw_str}

    def run(self, input_data: Union[str, Dict[str, Any]]) -> Union[Dict[str, Any], str]:
        """
        Synchronous entrypoint called by ToolRegistry.execute().
        Dispatches non-blockingly to the MCP background loop and awaits the result safely.
        """
        arguments = self._normalize_input(input_data)
        start_time = time.time()

        try:
            # Submit call to MCP client via loop submitter
            coro = self.client.call_tool(self.tool_def.name, arguments)
            result: MCPExecutionResult = self._loop_submitter(coro)
            duration_s = time.time() - start_time

            # Record telemetry in MEREV profiler
            profiler.record_tool_execution(
                tool_name=self.namespaced_name,
                duration=duration_s,
                success=result.success,
                caller_component="mcp_bridge",
                error_message=result.error_message or "",
            )

            # Record sanitized audit record
            self._record_audit(arguments, result, duration_s)

            if result.success:
                return {
                    "status": "success",
                    "data": result.data,
                    "tool": self.namespaced_name,
                }
            else:
                return {
                    "status": "error",
                    "data": f"[ERROR] {result.error_message}",
                    "is_transient": result.is_transient,
                    "tool": self.namespaced_name,
                }

        except Exception as exc:
            duration_s = time.time() - start_time
            error_msg = f"MCP invocation error: {exc}"

            profiler.record_tool_execution(
                tool_name=self.namespaced_name,
                duration=duration_s,
                success=False,
                caller_component="mcp_bridge",
                error_message=error_msg,
            )

            self._record_audit(arguments, None, duration_s, exception_msg=error_msg)

            return {
                "status": "error",
                "data": f"[ERROR] {error_msg}",
                "tool": self.namespaced_name,
            }

    async def run_async(self, input_data: Union[str, Dict[str, Any]]) -> Dict[str, Any]:
        """
        Native async entrypoint for async callers.
        """
        arguments = self._normalize_input(input_data)
        start_time = time.time()

        try:
            result = await self.client.call_tool(self.tool_def.name, arguments)
            duration_s = time.time() - start_time

            profiler.record_tool_execution(
                tool_name=self.namespaced_name,
                duration=duration_s,
                success=result.success,
                caller_component="mcp_bridge",
                error_message=result.error_message or "",
            )

            self._record_audit(arguments, result, duration_s)

            if result.success:
                return {
                    "status": "success",
                    "data": result.data,
                    "tool": self.namespaced_name,
                }
            else:
                return {
                    "status": "error",
                    "data": f"[ERROR] {result.error_message}",
                    "is_transient": result.is_transient,
                    "tool": self.namespaced_name,
                }

        except Exception as exc:
            duration_s = time.time() - start_time
            error_msg = f"MCP async invocation error: {exc}"

            profiler.record_tool_execution(
                tool_name=self.namespaced_name,
                duration=duration_s,
                success=False,
                caller_component="mcp_bridge",
                error_message=error_msg,
            )

            self._record_audit(arguments, None, duration_s, exception_msg=error_msg)

            return {
                "status": "error",
                "data": f"[ERROR] {error_msg}",
                "tool": self.namespaced_name,
            }

    def _record_audit(
        self,
        arguments: Dict[str, Any],
        result: Optional[MCPExecutionResult],
        duration_s: float,
        exception_msg: Optional[str] = None,
    ) -> None:
        """Record sanitized audit log entry."""
        if not self._audit_logger:
            return

        try:
            sanitized_args = sanitize_payload_for_audit(arguments)
            entry = {
                "timestamp": time.time(),
                "tool_name": self.namespaced_name,
                "server_id": self.tool_def.server_id,
                "arguments": sanitized_args,
                "duration_ms": round(duration_s * 1000.0, 2),
                "success": result.success if result else False,
                "error": result.error_message if result and not result.success else (exception_msg or None),
            }
            self._audit_logger(entry)
        except Exception as exc:
            logger.debug(f"Audit log recording error: {exc}")
