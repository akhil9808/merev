"""
MEREV AI OS — MCP Bridge Manager Subsystem.

Coordinates the lifecycle of all configured MCP server clients:
- Loads declarative configuration from config/mcp_servers.json.
- Runs an isolated background event loop thread for non-blocking STDIO processing.
- Dynamically discovers, namespaces, and exposes MCP tools to ToolRegistry.
- Manages lazy startup, health checks, audit logging, and graceful shutdown.
"""

from __future__ import annotations

import asyncio
import atexit
from concurrent.futures import Future as ConcurrentFuture
import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.mcp.mcp_client import MCPClient
from core.mcp.mcp_process_manager import MCPProcessManager
from core.mcp.mcp_tool_adapter import MCPToolAdapter
from core.mcp.mcp_types import (
    MCPServerConfig,
    MCPServerStatus,
    MCPToolDefinition,
)

logger = logging.getLogger("merev.mcp.bridge")

DEFAULT_CONFIG_PATH = Path("config/mcp_servers.json")
DEFAULT_AUDIT_LOG_PATH = Path("data/tool_audit_log.json")


class MCPBridgeManager:
    """
    Subsystem manager for local Model Context Protocol (MCP) integrations.
    """

    _instance: Optional[MCPBridgeManager] = None
    _instance_lock = threading.Lock()

    def __init__(
        self,
        config_path: Path = DEFAULT_CONFIG_PATH,
        audit_log_path: Path = DEFAULT_AUDIT_LOG_PATH,
    ) -> None:
        self.config_path = Path(config_path)
        self.audit_log_path = Path(audit_log_path)

        self._server_configs: Dict[str, MCPServerConfig] = {}
        self._clients: Dict[str, MCPClient] = {}
        self._adapters: Dict[str, MCPToolAdapter] = {}

        # Isolated background event loop thread (started lazily when needed)
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._loop_thread: Optional[threading.Thread] = None
        self._loop_ready = threading.Event()
        self._loop_lock = threading.Lock()
        self._is_running: bool = False

        self.reload_configuration()
        if any(cfg.enabled and cfg.auto_start for cfg in self._server_configs.values()):
            self._init_background_loop()
        self._register_lifecycle_hook()

    def _register_lifecycle_hook(self) -> None:
        try:
            from core.runtime.resource_lifecycle import (
                ComponentLifecycleHook,
                get_lifecycle_registry,
            )

            get_lifecycle_registry().register(
                ComponentLifecycleHook(
                    name="mcp_bridge",
                    estimated_ram_mb=80.0,
                    is_loaded_fn=lambda: bool(self._clients) or self._is_running,
                    active_ops_fn=self.active_server_count,
                    unload_fn=lambda force=False: (
                        (self.shutdown_all() or True)
                        if (force or self.active_server_count() == 0)
                        else False
                    ),
                    shutdown_fn=self.shutdown_all,
                    status_fn=self.get_lifecycle_status,
                )
            )
        except Exception:
            pass

    def is_running(self) -> bool:
        return bool(self._is_running and self._loop_thread and self._loop_thread.is_alive())

    def active_server_count(self) -> int:
        count = 0
        for client in self._clients.values():
            pm = getattr(client, "_process_manager", None) or getattr(client, "process_manager", None)
            if pm is not None and callable(getattr(pm, "is_alive", None)):
                try:
                    if pm.is_alive():
                        count += 1
                except Exception:
                    pass
        return count

    def get_lifecycle_status(self) -> Dict[str, Any]:
        return {
            "loop_running": self.is_running(),
            "configured_servers": len(self._server_configs),
            "clients_count": len(self._clients),
            "active_subprocesses": self.active_server_count(),
            "registered_tools": len(self._adapters),
        }

    @classmethod
    def get_instance(cls, config_path: Optional[Path] = None) -> MCPBridgeManager:
        """Singleton accessor for application-wide MCP bridge manager."""
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(config_path=config_path or DEFAULT_CONFIG_PATH)
            return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton (for test isolation)."""
        with cls._instance_lock:
            if cls._instance is not None:
                cls._instance.shutdown_all()
                cls._instance = None

    def _init_background_loop(self) -> None:
        """Start a dedicated daemon thread running a clean asyncio event loop."""
        with self._loop_lock:
            if self._loop_thread and self._loop_thread.is_alive():
                return

            self._loop_ready.clear()
            self._loop_thread = threading.Thread(
                target=self._run_loop,
                name="MEREV-MCP-WorkerLoop",
                daemon=True,
            )
            self._loop_thread.start()
            self._loop_ready.wait(timeout=5.0)

    def _run_loop(self) -> None:
        """Worker thread entrypoint."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._is_running = True
        self._loop_ready.set()
        try:
            self._loop.run_forever()
        finally:
            try:
                # Cancel remaining tasks
                pending = asyncio.all_tasks(self._loop)
                for task in pending:
                    task.cancel()
                self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                self._loop.close()
            except Exception:
                pass
            self._is_running = False

    def submit_coroutine(self, coro: Any, timeout: Optional[float] = None) -> Any:
        """
        Thread-safe submission of an async coroutine to the MCP worker loop.
        Never blocks MEREV's main event loop.
        """
        if not self._is_running or not self._loop:
            self._init_background_loop()
        if not self._is_running or not self._loop:
            raise RuntimeError("MCP worker event loop is not running")

        fut: ConcurrentFuture = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    def reload_configuration(self) -> None:
        """Load or reload declarative server configs from local JSON file."""
        self._server_configs.clear()

        if not self.config_path.exists():
            logger.debug(f"MCP configuration file '{self.config_path}' does not exist; no servers configured.")
            return

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            raw_servers = data.get("mcp_servers", {})
            for server_id, server_data in raw_servers.items():
                if isinstance(server_data, dict):
                    cfg = MCPServerConfig.from_dict(server_id, server_data)
                    self._server_configs[cfg.server_id] = cfg
                    logger.debug(f"[MCP] Loaded server config: {cfg.server_id} (enabled={cfg.enabled})")

        except Exception as exc:
            logger.error(f"[MCP] Failed to load configuration from '{self.config_path}': {exc}")

    def initialize_enabled_servers(self) -> None:
        """
        Discover tools from all enabled servers. Auto-start servers with auto_start=True.
        All servers disabled by default.
        """
        for server_id, cfg in self.config_configs().items():
            if not cfg.enabled:
                continue

            try:
                client = self._get_or_create_client(cfg)
                if cfg.auto_start:
                    self.submit_coroutine(client.connect())
                # Discover tools
                tool_defs = self.submit_coroutine(client.list_tools())
                self._register_tool_adapters(client, tool_defs)
            except Exception as exc:
                logger.warning(f"[MCP:{server_id}] Failed to initialize server: {exc}")

    def config_configs(self) -> Dict[str, MCPServerConfig]:
        return dict(self._server_configs)

    def _get_or_create_client(self, config: MCPServerConfig) -> MCPClient:
        if config.server_id in self._clients:
            return self._clients[config.server_id]

        pm = MCPProcessManager(config)
        client = MCPClient(pm, config)
        self._clients[config.server_id] = client
        return client

    def _register_tool_adapters(self, client: MCPClient, tool_defs: List[MCPToolDefinition]) -> None:
        for t_def in tool_defs:
            adapter = MCPToolAdapter(
                client=client,
                tool_def=t_def,
                loop_submitter=self.submit_coroutine,
                audit_logger=self._record_audit_log,
            )
            self._adapters[t_def.namespaced_name] = adapter
            logger.info(f"[MCP] Registered tool adapter: {t_def.namespaced_name} (cap={adapter.required_capability})")

    def get_adapter(self, namespaced_name: str) -> Optional[MCPToolAdapter]:
        """Retrieve tool adapter by namespaced name (e.g. mcp__mock__echo)."""
        adapter = self._adapters.get(namespaced_name)
        if adapter is not None:
            return adapter

        # If not discovered yet, check if matching server is enabled and discover on demand
        if namespaced_name.startswith("mcp__"):
            parts = namespaced_name.split("__")
            if len(parts) >= 3:
                server_id = parts[1]
                cfg = self._server_configs.get(server_id)
                if cfg and cfg.enabled:
                    try:
                        client = self._get_or_create_client(cfg)
                        tool_defs = self.submit_coroutine(client.list_tools())
                        self._register_tool_adapters(client, tool_defs)
                        return self._adapters.get(namespaced_name)
                    except Exception as exc:
                        logger.warning(f"[MCP:{server_id}] On-demand tool discovery failed: {exc}")

        return None

    def list_mcp_tools(self) -> List[str]:
        """Return names of all currently registered MCP tools."""
        return sorted(self._adapters.keys())

    def has_mcp_tool(self, tool_name: str) -> bool:
        if not tool_name.startswith("mcp__"):
            return False
        return self.get_adapter(tool_name) is not None

    def get_required_capability(self, tool_name: str) -> Optional[str]:
        """Return declared required capability for an MCP tool."""
        adapter = self.get_adapter(tool_name)
        if adapter is not None:
            return adapter.required_capability
        return None

    def _record_audit_log(self, entry: Dict[str, Any]) -> None:
        """Thread-safe append of sanitized audit record to data/tool_audit_log.json."""
        try:
            self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
            existing: List[Dict[str, Any]] = []

            if self.audit_log_path.exists():
                try:
                    with open(self.audit_log_path, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                        if isinstance(raw, list):
                            existing = raw
                except Exception:
                    existing = []

            existing.append(entry)

            # Cap audit log to last 500 entries to prevent infinite file growth
            if len(existing) > 500:
                existing = existing[-500:]

            with open(self.audit_log_path, "w", encoding="utf-8") as f:
                json.dump(existing, f, indent=2)

        except Exception as exc:
            logger.debug(f"[MCP] Failed to append to audit log: {exc}")

    def shutdown_all(self) -> None:
        """Gracefully terminate all running MCP server processes and stop worker thread."""
        logger.info("[MCP] Shutting down all MCP server processes...")

        # Close all clients and ensure process managers are stopped
        for server_id, client in list(self._clients.items()):
            try:
                if self._is_running and self._loop:
                    self.submit_coroutine(client.close(), timeout=5.0)
            except Exception as exc:
                logger.warning(f"[MCP:{server_id}] Error closing client during shutdown: {exc}")
                pm = getattr(client, "_process_manager", None) or getattr(client, "process_manager", None)
                if pm is not None and callable(getattr(pm, "stop", None)) and self._is_running and self._loop:
                    try:
                        self.submit_coroutine(pm.stop(timeout_seconds=1.5), timeout=3.0)
                    except Exception:
                        pass

        self._clients.clear()
        self._adapters.clear()

        # Stop worker event loop
        if self._loop and self._is_running:
            try:
                self._loop.call_soon_threadsafe(self._loop.stop)
            except Exception:
                pass

        if self._loop_thread and self._loop_thread.is_alive():
            if threading.current_thread() is not self._loop_thread:
                self._loop_thread.join(timeout=3.0)
            self._loop_thread = None

        self._loop = None
        self._is_running = False
        logger.info("[MCP] Shutdown complete.")


def _atexit_shutdown_mcp() -> None:
    if MCPBridgeManager._instance is not None:
        MCPBridgeManager._instance.shutdown_all()


atexit.register(_atexit_shutdown_mcp)
