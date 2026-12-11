"""
MEREV AI OS — MCP Process Manager Subsystem.

Supervises local STDIO MCP server child processes:
- Enforces shell=False, executable allowlists, sanitized arguments, and restricted environments.
- Integrates Windows Job Objects with explicit failure handling.
- Segregates stdout (protocol messages only) from stderr (diagnostic ring buffer).
- Enforces graceful shutdown, force-kill fallback, and orphaned process cleanup.
"""

from __future__ import annotations

import asyncio
from collections import deque
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Deque, Dict, List, Optional, Tuple

from core.mcp.mcp_types import MCPServerConfig, MCPServerStatus
from core.mcp.windows_job import WindowsJobContainment

logger = logging.getLogger("merev.mcp.process")

# Base executable names permitted for local MCP servers
ALLOWED_EXECUTABLES = frozenset({
    "python",
    "python.exe",
    "python3",
    "python3.exe",
    "node",
    "node.exe",
    "npx",
    "npx.cmd",
})

# System environment variables safe to inherit
SAFE_SYSTEM_ENV_VARS = frozenset({
    # Windows
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "PATH",
    "PATHEXT",
    "TEMP",
    "TMP",
    "USERPROFILE",
    "HOMEPATH",
    "HOMEDRIVE",
    "COMSPEC",
    "LOCALAPPDATA",
    "APPDATA",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "COMMONPROGRAMFILES",
    # Unix / Linux
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "LANG",
    "LC_ALL",
    "TMPDIR",
})

# Blocked patterns in environment variable keys to prevent credential leakage
BLOCKED_ENV_KEY_PATTERNS = (
    "KEY",
    "SECRET",
    "TOKEN",
    "PASSWORD",
    "CREDENTIAL",
    "AUTH",
    "PRIVATE",
)


class MCPProcessManager:
    """
    Supervises a single child process running an MCP server over STDIO.
    """

    def __init__(self, config: MCPServerConfig) -> None:
        self.config = config
        self._status: MCPServerStatus = MCPServerStatus.STOPPED
        self._process: Optional[asyncio.subprocess.Process] = None
        self._pid: Optional[int] = None
        self._job_containment = WindowsJobContainment()
        self._contained: bool = False
        self._containment_report: str = "Not started"

        # Separate circular buffer for stderr lines (max 100 lines)
        self._stderr_buffer: Deque[str] = deque(maxlen=100)
        self._stderr_task: Optional[asyncio.Task] = None

        # Lock for starting/stopping
        self._lifecycle_lock = asyncio.Lock()
        self._restart_count: int = 0
        self._last_exit_code: Optional[int] = None

    @property
    def status(self) -> MCPServerStatus:
        return self._status

    @property
    def pid(self) -> Optional[int]:
        return self._pid

    @property
    def is_contained(self) -> bool:
        """Truthful containment status — True only if verified by Windows Job Object."""
        return self._contained

    @property
    def containment_report(self) -> str:
        return self._containment_report

    @property
    def recent_stderr(self) -> List[str]:
        """Return snapshot of recent stderr diagnostic lines."""
        return list(self._stderr_buffer)

    def is_alive(self) -> bool:
        if self._process is None:
            return False
        return self._process.returncode is None

    def _validate_executable(self, cmd: str) -> str:
        """
        Validate command against executable allowlist and sanitize shell characters.
        Returns resolved absolute or allowlisted executable path.
        """
        if not cmd or not cmd.strip():
            raise ValueError("Command cannot be empty")

        clean_cmd = cmd.strip()

        # Reject any shell metacharacters
        dangerous_chars = ('&', '|', ';', '>', '<', '$', '`', '\n', '\r')
        if any(char in clean_cmd for char in dangerous_chars):
            raise ValueError(f"Command contains prohibited shell characters: {clean_cmd}")

        base_name = os.path.basename(clean_cmd).lower()

        # Check if in standard executable allowlist
        if base_name in ALLOWED_EXECUTABLES:
            resolved = shutil.which(clean_cmd)
            if resolved:
                return resolved
            return clean_cmd

        # Check if absolute path
        if os.path.isabs(clean_cmd):
            if os.path.isfile(clean_cmd) and os.access(clean_cmd, os.X_OK):
                return clean_cmd
            raise FileNotFoundError(f"Allowlisted absolute command does not exist or is not executable: {clean_cmd}")

        raise PermissionError(
            f"Executable '{clean_cmd}' is not in the approved MCP executable allowlist: {sorted(ALLOWED_EXECUTABLES)}"
        )

    def _validate_arguments(self, args: Tuple[str, ...]) -> List[str]:
        """Validate and sanitize argument list."""
        validated = []
        for arg in args:
            arg_str = str(arg)
            if "\0" in arg_str:
                raise ValueError("Argument contains null byte")
            validated.append(arg_str)
        return validated

    def _sanitize_environment(self, custom_env: Dict[str, str]) -> Dict[str, str]:
        """
        Build restricted environment.
        Inherits safe system variables and configured server env, stripping any potential credentials.
        """
        sanitized: Dict[str, str] = {}

        # 1. Inherit safe system environment variables
        for key, val in os.environ.items():
            if key.upper() in SAFE_SYSTEM_ENV_VARS:
                sanitized[key] = val

        # 2. Add explicitly configured server env vars, blocking accidental secrets
        for key, val in custom_env.items():
            key_upper = key.upper()
            if any(pat in key_upper for pat in BLOCKED_ENV_KEY_PATTERNS):
                logger.warning(
                    f"[MCP:{self.config.server_id}] Configured environment variable '{key}' "
                    "contains a sensitive pattern and was blocked from subprocess inheritance."
                )
                continue
            sanitized[key] = str(val)

        # Force unbuffered Python/Node output if applicable
        sanitized["PYTHONUNBUFFERED"] = "1"
        sanitized["NODE_NO_WARNINGS"] = "1"

        return sanitized

    def _resolve_working_directory(self) -> str:
        """Resolve and validate working directory."""
        if self.config.cwd:
            target = os.path.abspath(self.config.cwd)
            if not os.path.isdir(target):
                raise FileNotFoundError(f"Configured working directory does not exist: {target}")
            return target
        return os.getcwd()

    async def start(self) -> bool:
        """
        Start the MCP server child process over STDIO.
        """
        async with self._lifecycle_lock:
            if self.is_alive():
                return True

            self._status = MCPServerStatus.STARTING
            self._stderr_buffer.clear()

            try:
                cmd_path = self._validate_executable(self.config.command)
                cmd_args = self._validate_arguments(self.config.args)
                full_cmd = [cmd_path] + cmd_args
                env = self._sanitize_environment(self.config.env)
                cwd = self._resolve_working_directory()

                logger.info(f"[MCP:{self.config.server_id}] Spawning process: {full_cmd} (cwd={cwd})")

                # Spawn async subprocess with shell=False
                self._process = await asyncio.create_subprocess_exec(
                    *full_cmd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=cwd,
                    env=env,
                )

                self._pid = self._process.pid

                # Attempt Windows Job Object assignment
                if self._job_containment.is_windows:
                    success, err = self._job_containment.assign_process(self._pid)
                    self._contained = success
                    if success:
                        self._containment_report = f"Contained in Windows Job Object (PID={self._pid})"
                        logger.info(f"[MCP:{self.config.server_id}] {self._containment_report}")
                    else:
                        self._containment_report = f"Job Object assignment failed: {err}"
                        logger.warning(f"[MCP:{self.config.server_id}] {self._containment_report}")
                else:
                    self._contained = False
                    self._containment_report = f"Non-Windows platform ({sys.platform}) - Job Objects unavailable"

                # Start background stderr reader
                if self._process.stderr:
                    self._stderr_task = asyncio.create_task(self._read_stderr_loop(self._process.stderr))

                self._status = MCPServerStatus.READY
                return True

            except Exception as exc:
                self._status = MCPServerStatus.ERROR
                self._containment_report = f"Startup failed: {exc}"
                logger.error(f"[MCP:{self.config.server_id}] Failed to start subprocess: {exc}")
                await self._cleanup_process()
                return False

    async def _read_stderr_loop(self, stream: asyncio.StreamReader) -> None:
        """Continuously read stderr into circular buffer without blocking stdout."""
        try:
            while True:
                line_bytes = await stream.readline()
                if not line_bytes:
                    break
                line = line_bytes.decode("utf-8", errors="replace").rstrip()
                if line:
                    self._stderr_buffer.append(line)
                    logger.debug(f"[MCP:{self.config.server_id}:stderr] {line}")
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.debug(f"[MCP:{self.config.server_id}] Stderr reader error: {exc}")

    async def write_line(self, line: str) -> None:
        """Write a newline-terminated string to subprocess stdin."""
        if not self.is_alive() or not self._process or not self._process.stdin:
            raise ConnectionResetError(f"MCP server '{self.config.server_id}' is not running")

        encoded = line.strip().encode("utf-8") + b"\n"
        self._process.stdin.write(encoded)
        await self._process.stdin.drain()

    async def read_stdout_line(self) -> Optional[str]:
        """Read a single line from subprocess stdout."""
        if not self.is_alive() or not self._process or not self._process.stdout:
            raise ConnectionResetError(f"MCP server '{self.config.server_id}' is not running")

        line_bytes = await self._process.stdout.readline()
        if not line_bytes:
            # EOF reached
            self._handle_unexpected_exit()
            return None

        return line_bytes.decode("utf-8", errors="replace").rstrip()

    def _handle_unexpected_exit(self) -> None:
        """Handle subprocess exit detected during read."""
        if self._process:
            self._last_exit_code = self._process.returncode
        self._status = MCPServerStatus.CRASHED
        logger.warning(
            f"[MCP:{self.config.server_id}] Process exited unexpectedly "
            f"(returncode={self._last_exit_code}). Recent stderr: {list(self._stderr_buffer)[-3:]}"
        )

    async def stop(self, timeout_seconds: float = 3.0) -> None:
        """
        Gracefully stop the MCP server process, falling back to force-kill if unresponsive.
        """
        async with self._lifecycle_lock:
            await self._cleanup_process(timeout_seconds=timeout_seconds)
            self._status = MCPServerStatus.STOPPED

    async def _cleanup_process(self, timeout_seconds: float = 3.0) -> None:
        """Internal teardown of process and tasks."""
        if self._stderr_task and not self._stderr_task.done():
            self._stderr_task.cancel()
            try:
                await self._stderr_task
            except (asyncio.CancelledError, Exception):
                pass
            self._stderr_task = None

        if self._process and self._process.returncode is None:
            pid = self._process.pid
            logger.info(f"[MCP:{self.config.server_id}] Terminating process PID={pid}")

            try:
                if self._process.stdin:
                    try:
                        self._process.stdin.close()
                    except Exception:
                        pass

                self._process.terminate()

                try:
                    await asyncio.wait_for(self._process.wait(), timeout=timeout_seconds)
                except asyncio.TimeoutError:
                    logger.warning(f"[MCP:{self.config.server_id}] Process PID={pid} did not exit in {timeout_seconds}s; killing.")
                    self._process.kill()
                    await asyncio.sleep(0.1)

            except ProcessLookupError:
                pass
            except Exception as exc:
                logger.warning(f"[MCP:{self.config.server_id}] Error stopping process PID={pid}: {exc}")

        self._process = None
        self._pid = None
        self._job_containment.close()
        self._contained = False

    async def restart(self) -> bool:
        """Stop and restart the server subprocess."""
        self._restart_count += 1
        await self.stop()
        return await self.start()
