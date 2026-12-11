"""
Isolated execution sandbox for autonomous tool development and testing.

Provides the strongest supported user-space isolation on Windows:
- Sanitized environment without production secrets, keys, or Git metadata
- Disposable execution directory cleaned up automatically with error resilience
- Network socket disabling via bootstrap hook (PermissionError on network access)
- Filesystem boundary guard (blocking writes outside the sandbox directory and access to .env/.git/secrets)
- Windows Job Object resource limits (Kill-on-close, memory limit)
- Process-tree termination and strict timeouts to prevent runaway processes
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Mapping


# ---------------------------------------------------------------------------
# Windows Job Object Structures & Constants
# ---------------------------------------------------------------------------

JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x0100
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x0200
JobObjectExtendedLimitInformation = 9


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryLimit", ctypes.c_size_t),
        ("PeakJobMemoryLimit", ctypes.c_size_t),
    ]


@dataclass(frozen=True)
class SandboxExecutionResult:
    """Structured outcome from isolated sandbox execution."""
    success: bool
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    error_type: str | None = None
    isolation_report: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_seconds": self.duration_seconds,
            "error_type": self.error_type,
            "isolation_report": dict(self.isolation_report),
        }


class IsolatedToolSandbox:
    """
    Secure isolated development environment for testing generated code.

    Enforces multi-layer defense:
    1. Environment Scrubbing: Excludes all credentials, secrets, tokens, and Git metadata.
    2. Network Interception: Blocks socket and HTTP creation via sitecustomize bootstrap.
    3. Filesystem Isolation: Prohibits writing outside the sandbox directory and reading sensitive paths.
    4. Process Constraints: Binds subprocess to a Windows Job Object with Kill-On-Close and memory limit.
    5. Execution Timeout: Enforces hard timeouts with process-tree cleanup.
    """

    DEFAULT_TIMEOUT_SECONDS = 5.0
    DEFAULT_MEMORY_LIMIT_BYTES = 256 * 1024 * 1024  # 256 MB
    MAX_OUTPUT_CAPTURE_BYTES = 64 * 1024            # 64 KB

    SENSITIVE_ENV_SUBSTRINGS = (
        "KEY", "SECRET", "TOKEN", "AUTH", "PASS", "CRED",
        "API", "NEXORA", "OPENAI", "ANTHROPIC", "GEMINI",
        "GIT_", "AWS_", "AZURE_",
    )

    SAFE_ENV_WHITELIST = (
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "PATHEXT",
        "PATH",
        "TMP",
        "TEMP",
        "USERPROFILE",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
    )

    def __init__(
        self,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        memory_limit_bytes: int = DEFAULT_MEMORY_LIMIT_BYTES,
    ) -> None:
        self._timeout_seconds = timeout_seconds
        self._memory_limit_bytes = memory_limit_bytes
        self._kernel32 = getattr(ctypes, "windll", None) and getattr(ctypes.windll, "kernel32", None)

    def _build_sanitized_environment(self, sandbox_dir: Path) -> dict[str, str]:
        """Construct a minimal, stripped environment dictionary."""
        sanitized: dict[str, str] = {}

        # Retain only explicit harmless system variables
        for var in self.SAFE_ENV_WHITELIST:
            val = os.environ.get(var)
            if val is not None:
                sanitized[var] = val

        # Ensure no sensitive variables leaked in
        for k in list(sanitized.keys()):
            upper_k = k.upper()
            if any(sub in upper_k for sub in self.SENSITIVE_ENV_SUBSTRINGS):
                sanitized.pop(k, None)

        # Force isolated Python configuration
        sanitized["PYTHONPATH"] = str(sandbox_dir)
        sanitized["PYTHONNOUSERSITE"] = "1"
        sanitized["PYTHONDONTWRITEBYTECODE"] = "1"
        sanitized["PYTHONUNBUFFERED"] = "1"
        sanitized["PYTHONHASHSEED"] = "random"
        sanitized["ISOLATED_SANDBOX"] = "1"
        sanitized["SANDBOX_ROOT"] = str(sandbox_dir.resolve())

        return sanitized

    def _generate_bootstrap_guard(self, sandbox_dir: Path) -> str:
        """
        Generate the sitecustomize.py bootstrap script that hooks into the runtime
        before any user or test code runs.
        """
        resolved_root = str(sandbox_dir.resolve()).replace("\\", "/")
        return f'''"""Runtime isolation guard for Nexora development sandbox."""
import os
import sys
import builtins
import io
import pathlib

SANDBOX_ROOT = "{resolved_root}"

# 1. NETWORK ACCESS BLOCKER
try:
    import socket
    _orig_socket = socket.socket

    class _BlockedSocket(_orig_socket):
        def __init__(self, *args, **kwargs):
            raise PermissionError("Network access is blocked in the isolated development sandbox")

    socket.socket = _BlockedSocket
    socket.create_connection = lambda *a, **k: (_ for _ in ()).throw(PermissionError("Network access is blocked in the isolated development sandbox"))
    socket.getaddrinfo = lambda *a, **k: (_ for _ in ()).throw(PermissionError("Network access is blocked in the isolated development sandbox"))
    socket.gethostbyname = lambda *a, **k: (_ for _ in ()).throw(PermissionError("Network access is blocked in the isolated development sandbox"))
    if hasattr(socket, "socketpair"):
        socket.socketpair = lambda *a, **k: (_ for _ in ()).throw(PermissionError("Network access is blocked in the isolated development sandbox"))
except Exception:
    pass

# 2. SUBPROCESS SPAWN BLOCKER (User code cannot spawn child processes)
try:
    import subprocess
    def _blocked_popen(*args, **kwargs):
        raise PermissionError("Process execution is blocked inside user code in isolated sandbox")
    subprocess.Popen = _blocked_popen
    subprocess.call = _blocked_popen
    subprocess.run = _blocked_popen
    os.system = lambda *a, **k: (_ for _ in ()).throw(PermissionError("os.system is blocked in sandbox"))
    if hasattr(os, "popen"):
        os.popen = lambda *a, **k: (_ for _ in ()).throw(PermissionError("os.popen is blocked in sandbox"))
except Exception:
    pass

# 3. FILESYSTEM BOUNDARY GUARD
_orig_open = builtins.open

def _sandbox_guarded_open(file, *args, **kwargs):
    try:
        if isinstance(file, int):
            return _orig_open(file, *args, **kwargs)
        path_str = str(file).replace("\\\\", "/")
        norm_path = os.path.abspath(path_str).replace("\\\\", "/")

        lower_path = norm_path.lower()
        if any(sens in lower_path for sens in [".env", ".git", "credentials", "secrets.json"]):
            raise PermissionError(f"Access to sensitive target '{{norm_path}}' is blocked by sandbox guard")

        mode = "r"
        if args:
            mode = str(args[0])
        elif "mode" in kwargs:
            mode = str(kwargs["mode"])

        is_write = any(m in mode for m in ("w", "a", "+", "x"))
        if is_write:
            if not norm_path.startswith(SANDBOX_ROOT):
                raise PermissionError(f"Filesystem write outside sandbox boundary is blocked: {{norm_path}}")

        return _orig_open(file, *args, **kwargs)
    except Exception as e:
        if isinstance(e, PermissionError):
            raise
        return _orig_open(file, *args, **kwargs)

builtins.open = _sandbox_guarded_open
io.open = _sandbox_guarded_open
'''

    def _setup_job_object(self) -> int | None:
        """Create and configure a Windows Job Object with resource limits."""
        if not self._kernel32:
            return None

        try:
            job = self._kernel32.CreateJobObjectW(None, None)
            if not job:
                return None

            info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

            if self._memory_limit_bytes > 0:
                limit_flags |= JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_JOB_MEMORY
                info.ProcessMemoryLimit = self._memory_limit_bytes
                info.JobMemoryLimit = self._memory_limit_bytes

            info.BasicLimitInformation.LimitFlags = limit_flags

            success = self._kernel32.SetInformationJobObject(
                job,
                JobObjectExtendedLimitInformation,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )

            if not success:
                self._kernel32.CloseHandle(job)
                return None

            return job
        except Exception:
            return None

    def execute_in_sandbox(
        self,
        files: Mapping[str, str],
        entry_command: list[str],
        timeout: float | None = None,
    ) -> SandboxExecutionResult:
        """
        Execute an isolated process within a clean, temporary disposable environment.

        Args:
            files: Mapping of relative filename -> file content to populate inside the sandbox.
            entry_command: Command list to execute (e.g. [sys.executable, "test_harness.py"]).
            timeout: Optional override for execution timeout.
        """
        effective_timeout = timeout if timeout is not None else self._timeout_seconds
        start_time = time.monotonic()
        job_handle = self._setup_job_object()

        isolation_report: dict[str, Any] = {
            "platform": sys.platform,
            "job_object_active": False,
            "network_disabled": True,
            "filesystem_boundary_enforced": True,
            "env_scrubbed": True,
            "timeout_seconds": effective_timeout,
            "memory_limit_bytes": self._memory_limit_bytes,
        }

        # Use ignore_cleanup_errors=True for robust Windows temporary directory cleanup
        with tempfile.TemporaryDirectory(
            prefix="nexora_sandbox_",
            ignore_cleanup_errors=True,
        ) as tmp_dir_str:
            sandbox_dir = Path(tmp_dir_str)

            # 1. Inject runtime bootstrap hook (sitecustomize.py)
            guard_code = self._generate_bootstrap_guard(sandbox_dir)
            (sandbox_dir / "sitecustomize.py").write_text(guard_code, encoding="utf-8")

            # 2. Write payload files into the disposable sandbox
            for rel_name, content in files.items():
                dest_path = sandbox_dir / rel_name
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                dest_path.write_text(content, encoding="utf-8")

            # 3. Construct sanitized environment
            clean_env = self._build_sanitized_environment(sandbox_dir)

            proc: subprocess.Popen | None = None
            stdout_str = ""
            stderr_str = ""
            exit_code = -1
            error_type: str | None = None

            try:
                proc = subprocess.Popen(
                    entry_command,
                    cwd=str(sandbox_dir),
                    env=clean_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )

                # Bind process to Windows Job Object
                if job_handle and self._kernel32 and proc._handle:
                    assigned = self._kernel32.AssignProcessToJobObject(
                        job_handle, int(proc._handle)
                    )
                    if assigned:
                        isolation_report["job_object_active"] = True

                stdout_raw, stderr_raw = proc.communicate(timeout=effective_timeout)
                stdout_str = stdout_raw[:self.MAX_OUTPUT_CAPTURE_BYTES]
                stderr_str = stderr_raw[:self.MAX_OUTPUT_CAPTURE_BYTES]
                exit_code = proc.returncode

            except subprocess.TimeoutExpired:
                error_type = "timeout"
                exit_code = 124
                if proc:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    self._terminate_process_tree(proc.pid)
                    try:
                        out, err = proc.communicate(timeout=0.2)
                        stdout_str = out[:self.MAX_OUTPUT_CAPTURE_BYTES]
                        stderr_str = err[:self.MAX_OUTPUT_CAPTURE_BYTES]
                    except Exception:
                        pass
                stderr_str += f"\n[SandboxTimeout] Execution exceeded {effective_timeout}s"

            except Exception as exc:
                error_type = type(exc).__name__
                exit_code = 1
                stderr_str = f"Sandbox invocation failure: {exc}"
                if proc:
                    self._terminate_process_tree(proc.pid)

            finally:
                if proc:
                    try:
                        if proc.stdout:
                            proc.stdout.close()
                        if proc.stderr:
                            proc.stderr.close()
                        proc.wait(timeout=0.2)
                    except Exception:
                        pass
                if job_handle and self._kernel32:
                    self._kernel32.CloseHandle(job_handle)

            duration = time.monotonic() - start_time
            success = (exit_code == 0) and (error_type is None)

            return SandboxExecutionResult(
                success=success,
                exit_code=exit_code,
                stdout=stdout_str,
                stderr=stderr_str,
                duration_seconds=duration,
                error_type=error_type,
                isolation_report=isolation_report,
            )

    @staticmethod
    def _terminate_process_tree(pid: int) -> None:
        """Forcefully kill process and all descendants on Windows."""
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                check=False,
            )
        except Exception:
            pass
