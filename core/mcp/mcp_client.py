"""
MEREV AI OS — Model Context Protocol (MCP) Client.

Implements JSON-RPC 2.0 communication over local STDIO:
- Protocol handshake with version negotiation (2024-11-05) and initialized notification.
- Thread-safe / async request-response correlation via unique IDs (no cross-request pollution).
- Paginated tool discovery (tools/list with cursor support).
- Governed execution (tools/call) with non-blocking timeouts and failure recovery.
- Resilient message reader that isolates protocol errors without stalling.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from core.mcp.mcp_process_manager import MCPProcessManager
from core.mcp.mcp_types import (
    MCPExecutionResult,
    MCPServerConfig,
    MCPServerStatus,
    MCPToolDefinition,
)

logger = logging.getLogger("merev.mcp.client")

SUPPORTED_PROTOCOL_VERSIONS = ("2024-11-05", "2024-10-07")
DEFAULT_PROTOCOL_VERSION = "2024-11-05"


class MCPClient:
    """
    JSON-RPC 2.0 Client communicating with a single MCP server over STDIO.
    """

    def __init__(self, process_manager: MCPProcessManager, config: MCPServerConfig) -> None:
        self.pm = process_manager
        self.config = config

        self._request_counter: int = 0
        self._pending_requests: Dict[int, asyncio.Future] = {}
        self._reader_task: Optional[asyncio.Task] = None
        self._initialized: bool = False
        self._server_capabilities: Dict[str, Any] = {}
        self._server_info: Dict[str, Any] = {}
        self._negotiated_version: Optional[str] = None
        self._lock = asyncio.Lock()

    @property
    def server_id(self) -> str:
        return self.config.server_id

    @property
    def is_initialized(self) -> bool:
        return self._initialized and self.pm.is_alive()

    def _next_request_id(self) -> int:
        self._request_counter += 1
        return self._request_counter

    async def connect(self) -> bool:
        """
        Start process and initialize MCP protocol handshake.
        """
        async with self._lock:
            if self.is_initialized:
                return True

            started = await self.pm.start()
            if not started:
                return False

            # Start message reader loop
            if self._reader_task is None or self._reader_task.done():
                self._reader_task = asyncio.create_task(self._message_reader_loop())

            # Perform MCP initialization handshake
            try:
                success = await self._perform_initialization()
                if not success:
                    await self.pm.stop()
                    return False
                self._initialized = True
                return True
            except Exception as exc:
                logger.error(f"[MCP:{self.server_id}] Initialization handshake failed: {exc}")
                await self.pm.stop()
                return False

    async def _perform_initialization(self) -> bool:
        """
        Execute standard MCP initialization:
        1. Client -> Server: initialize
        2. Server -> Client: result (capabilities + protocolVersion)
        3. Client -> Server: notifications/initialized
        """
        init_payload = {
            "protocolVersion": DEFAULT_PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": True},
            },
            "clientInfo": {
                "name": "merev-ai-os",
                "version": "1.0.0",
            },
        }

        # Handshake timeout: use server timeout or at least 15s for cold start on Windows
        timeout = max(self.config.timeout_seconds, 15.0)
        resp = await self._send_request("initialize", init_payload, timeout_seconds=timeout)

        if "error" in resp:
            err = resp["error"]
            logger.error(f"[MCP:{self.server_id}] Server rejected initialization: {err}")
            return False

        result = resp.get("result", {})
        server_version = result.get("protocolVersion")
        self._server_capabilities = result.get("capabilities", {})
        self._server_info = result.get("serverInfo", {})

        # Protocol version negotiation
        if server_version in SUPPORTED_PROTOCOL_VERSIONS:
            self._negotiated_version = server_version
        elif server_version:
            logger.warning(
                f"[MCP:{self.server_id}] Server returned unverified protocolVersion '{server_version}'; "
                f"falling back to compatible subset."
            )
            self._negotiated_version = str(server_version)
        else:
            self._negotiated_version = DEFAULT_PROTOCOL_VERSION

        logger.info(
            f"[MCP:{self.server_id}] Handshake successful (version={self._negotiated_version}, "
            f"server={self._server_info.get('name', 'unknown')})"
        )

        # Send notifications/initialized (no response expected)
        await self._send_notification("notifications/initialized", {})
        return True

    async def _message_reader_loop(self) -> None:
        """
        Background reader coroutine. Reads stdout lines from subprocess,
        parses JSON-RPC messages, and resolves pending request futures by ID.
        """
        try:
            while True:
                line = await self.pm.read_stdout_line()
                if line is None:
                    # EOF: Subprocess closed stdout
                    break

                if not line.strip():
                    continue

                try:
                    message = json.loads(line)
                except Exception as exc:
                    logger.warning(f"[MCP:{self.server_id}] Dropping malformed JSON-RPC message: {line[:200]} ({exc})")
                    continue

                if not isinstance(message, dict):
                    continue

                req_id = message.get("id")

                # Handle Request Responses (matched by integer/string ID)
                if req_id is not None:
                    future = self._pending_requests.pop(req_id, None)
                    if future and not future.done():
                        future.set_result(message)
                    else:
                        logger.debug(f"[MCP:{self.server_id}] Received response for unknown or timed-out ID={req_id}")
                    continue

                # Handle Server Notifications
                method = message.get("method")
                if method:
                    logger.debug(f"[MCP:{self.server_id}] Received notification: {method}")
                    # In future phases, notifications like 'notifications/tools/list_changed' can invalidate tool caches

        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error(f"[MCP:{self.server_id}] Message reader encountered unexpected error: {exc}")
        finally:
            self._fail_all_pending(ConnectionResetError("MCP server process closed stdout"))

    def _fail_all_pending(self, exc: Exception) -> None:
        """Fail all currently outstanding futures when connection drops."""
        for req_id, fut in list(self._pending_requests.items()):
            if not fut.done():
                fut.set_exception(exc)
        self._pending_requests.clear()

    async def _send_request(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Send a JSON-RPC 2.0 request and await the correlated response.
        Enforces timeout_seconds without blocking the event loop.
        """
        if not self.pm.is_alive():
            raise ConnectionResetError(f"MCP server '{self.server_id}' is not running")

        req_id = self._next_request_id()
        payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params if params is not None else {},
        }

        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._pending_requests[req_id] = future

        timeout = timeout_seconds if timeout_seconds is not None else self.config.timeout_seconds

        try:
            line = json.dumps(payload, ensure_ascii=False)
            await self.pm.write_line(line)
            response = await asyncio.wait_for(future, timeout=timeout)
            return response

        except asyncio.TimeoutError:
            self._pending_requests.pop(req_id, None)
            raise TimeoutError(f"MCP request '{method}' (ID={req_id}) timed out after {timeout}s")
        except Exception:
            self._pending_requests.pop(req_id, None)
            raise

    async def _send_notification(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        """Send a one-way notification without waiting for a reply."""
        if not self.pm.is_alive():
            return

        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params if params is not None else {},
        }
        line = json.dumps(payload, ensure_ascii=False)
        await self.pm.write_line(line)

    async def list_tools(self) -> List[MCPToolDefinition]:
        """
        Discover tools exposed by this MCP server with cursor-based pagination.
        All tools are namespaced as 'mcp__<server_id>__<tool_name>'.
        Capabilities are ALWAYS derived from trusted local config, never from the server.
        """
        if not self.is_initialized:
            connected = await self.connect()
            if not connected:
                return []

        all_tools: List[MCPToolDefinition] = []
        cursor: Optional[str] = None

        while True:
            params: Dict[str, Any] = {}
            if cursor:
                params["cursor"] = cursor

            try:
                resp = await self._send_request("tools/list", params)
            except Exception as exc:
                logger.error(f"[MCP:{self.server_id}] tools/list request failed: {exc}")
                break

            if "error" in resp:
                logger.error(f"[MCP:{self.server_id}] tools/list returned error: {resp['error']}")
                break

            result = resp.get("result", {})
            raw_tools = result.get("tools", [])

            if isinstance(raw_tools, list):
                for item in raw_tools:
                    if not isinstance(item, dict):
                        continue
                    raw_name = str(item.get("name", "")).strip()
                    if not raw_name:
                        continue

                    namespaced = f"mcp__{self.server_id}__{raw_name}"
                    description = str(item.get("description", "")).strip()
                    input_schema = item.get("inputSchema", {})
                    if not isinstance(input_schema, dict):
                        input_schema = {"type": "object"}

                    # CRITICAL: Always use trusted capability from local configuration
                    tool_def = MCPToolDefinition(
                        server_id=self.server_id,
                        name=raw_name,
                        namespaced_name=namespaced,
                        description=description,
                        input_schema=input_schema,
                        required_capability=self.config.required_capability,
                    )
                    all_tools.append(tool_def)

            cursor = result.get("nextCursor")
            if not cursor:
                break

        return all_tools

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> MCPExecutionResult:
        """
        Execute an MCP tool via tools/call.
        Returns a structured MCPExecutionResult.
        """
        if not self.is_initialized:
            connected = await self.connect()
            if not connected:
                return MCPExecutionResult(
                    success=False,
                    data=None,
                    error_message=f"MCP server '{self.server_id}' could not be started",
                    is_transient=True,
                    server_id=self.server_id,
                    tool_name=tool_name,
                )

        # Strip namespace if provided
        prefix = f"mcp__{self.server_id}__"
        target_name = tool_name[len(prefix):] if tool_name.startswith(prefix) else tool_name

        params = {
            "name": target_name,
            "arguments": arguments if isinstance(arguments, dict) else {},
        }

        start_time = time.time()

        try:
            resp = await self._send_request("tools/call", params)
            duration_ms = (time.time() - start_time) * 1000.0

            if "error" in resp:
                err = resp["error"]
                msg = err.get("message") if isinstance(err, dict) else str(err)
                return MCPExecutionResult(
                    success=False,
                    data=None,
                    error_message=f"MCP Server Error ({err.get('code', 'UNKNOWN')}): {msg}",
                    latency_ms=duration_ms,
                    is_transient=False,
                    server_id=self.server_id,
                    tool_name=target_name,
                )

            result = resp.get("result", {})
            content = result.get("content", [])
            is_error = bool(result.get("isError", False))

            # Parse content array per MCP specification
            text_outputs = []
            if isinstance(content, list):
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text_outputs.append(str(item.get("text", "")))
                    else:
                        text_outputs.append(str(item))
            else:
                text_outputs.append(str(content))

            output_text = "\n".join(text_outputs) if text_outputs else str(result)

            if is_error:
                return MCPExecutionResult(
                    success=False,
                    data=output_text,
                    error_message=output_text,
                    latency_ms=duration_ms,
                    is_transient=False,
                    server_id=self.server_id,
                    tool_name=target_name,
                )

            return MCPExecutionResult(
                success=True,
                data=output_text,
                latency_ms=duration_ms,
                server_id=self.server_id,
                tool_name=target_name,
            )

        except TimeoutError as exc:
            duration_ms = (time.time() - start_time) * 1000.0
            return MCPExecutionResult(
                success=False,
                data=None,
                error_message=str(exc),
                latency_ms=duration_ms,
                is_transient=True,
                server_id=self.server_id,
                tool_name=target_name,
            )
        except Exception as exc:
            duration_ms = (time.time() - start_time) * 1000.0
            return MCPExecutionResult(
                success=False,
                data=None,
                error_message=f"MCP execution exception: {exc}",
                latency_ms=duration_ms,
                is_transient=False,
                server_id=self.server_id,
                tool_name=target_name,
            )

    async def ping(self) -> bool:
        """Send a lightweight ping to verify connection health."""
        if not self.pm.is_alive():
            return False
        try:
            resp = await self._send_request("ping", {}, timeout_seconds=5.0)
            return "error" not in resp
        except Exception:
            return False

    async def close(self) -> None:
        """Teardown client and stop subprocess."""
        self._initialized = False
        if self._reader_task and not self._reader_task.done():
            self._reader_task.cancel()
            try:
                await self._reader_task
            except (asyncio.CancelledError, Exception):
                pass
            self._reader_task = None

        self._fail_all_pending(ConnectionResetError("MCPClient was closed"))
        await self.pm.stop()
