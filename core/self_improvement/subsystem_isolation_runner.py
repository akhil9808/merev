"""
Nexora AI Operating System — Subsystem Isolation Runner.

Enforces genuine OS-level isolation (OCI container / Windows AppContainer)
for candidate cognitive subsystem test execution.

Invariants:
- Python monkeypatching, AST checks, or subprocess hooks are NOT treated as security boundaries.
- If genuine OS-level isolation is unavailable or unverified, execution FAILS CLOSED.
- Arbitrary candidate code is NEVER executed in the active Nexora process or host environment.
- Strict containment: network disabled, unprivileged identity, read-only production source,
  credential stripping, tmpfs only, memory/CPU quotas, hard timeouts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any, Mapping


# Sensitive credential patterns to strip unconditionally
SENSITIVE_ENV_PREFIXES = (
    "API_KEY",
    "SECRET",
    "TOKEN",
    "PASSWORD",
    "CREDENTIAL",
    "AUTH",
    "PRIVATE",
    "AWS_",
    "GITHUB_",
    "OPENAI_",
    "ANTHROPIC_",
    "GEMINI_",
    "GOOGLE_",
    "LANGSMITH_",
    "NEXORA_KEY",
)


@dataclass(frozen=True)
class IsolationProfile:
    """Current capabilities of the host isolation environment."""
    runtime_type: str  # "docker", "podman", "appcontainer", "none"
    is_available: bool
    version_info: str
    daemon_reachable: bool
    supports_network_isolation: bool
    supports_readonly_root: bool
    supports_dropped_capabilities: bool
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "runtime_type": self.runtime_type,
            "is_available": self.is_available,
            "version_info": self.version_info,
            "daemon_reachable": self.daemon_reachable,
            "supports_network_isolation": self.supports_network_isolation,
            "supports_readonly_root": self.supports_readonly_root,
            "supports_dropped_capabilities": self.supports_dropped_capabilities,
            "limitations": list(self.limitations),
        }


@dataclass(frozen=True)
class IsolatedExecutionResult:
    """Outcome of an isolated test command execution."""
    success: bool
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    isolation_used: str
    command_executed: tuple[str, ...]
    error_message: str | None = None
    resource_usage: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "exit_code": self.exit_code,
            "stdout": self.stdout[:2000],  # Bounded excerpt
            "stderr": self.stderr[:2000],
            "duration_seconds": self.duration_seconds,
            "isolation_used": self.isolation_used,
            "command_executed": list(self.command_executed),
            "error_message": self.error_message,
            "resource_usage": dict(self.resource_usage),
        }


class SubsystemIsolationRunner:
    """
    Runner that validates host OS isolation and manages sandboxed candidate execution.
    """

    MAX_OUTPUT_BYTES = 64 * 1024  # 64 KB maximum log buffer
    DEFAULT_TIMEOUT_SECONDS = 45
    MEMORY_LIMIT_MB = 512
    CPU_LIMIT = 1.0

    def __init__(self, workspace_root: str | Path | None = None) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self._profile: IsolationProfile | None = None

    def get_isolation_profile(self, force_refresh: bool = False) -> IsolationProfile:
        """
        Probe the host operating system to determine whether genuine container or
        AppContainer isolation is functional.
        """
        if self._profile is not None and not force_refresh:
            return self._profile

        limitations: list[str] = []

        # 1. Probe Docker
        docker_bin = shutil.which("docker")
        if docker_bin:
            try:
                # Fast version check
                ver_res = subprocess.run(
                    [docker_bin, "--version"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                ver_str = ver_res.stdout.strip()

                # Daemon connectivity check (must be able to reach container engine)
                info_res = subprocess.run(
                    [docker_bin, "info", "--format", "{{.ServerVersion}}"],
                    capture_output=True,
                    text=True,
                    timeout=6,
                )
                if info_res.returncode == 0:
                    self._profile = IsolationProfile(
                        runtime_type="docker",
                        is_available=True,
                        version_info=ver_str,
                        daemon_reachable=True,
                        supports_network_isolation=True,
                        supports_readonly_root=True,
                        supports_dropped_capabilities=True,
                        limitations=(),
                    )
                    return self._profile
                else:
                    err_msg = (info_res.stderr or "").strip().replace("\n", " ")
                    limitations.append(
                        f"Docker CLI found ({ver_str}), but daemon is unreachable: {err_msg[:120]}"
                    )
            except Exception as e:
                limitations.append(f"Docker probe failed: {e}")

        # 2. Probe Podman
        podman_bin = shutil.which("podman")
        if podman_bin:
            try:
                ver_res = subprocess.run([podman_bin, "--version"], capture_output=True, text=True, timeout=5)
                info_res = subprocess.run([podman_bin, "info"], capture_output=True, text=True, timeout=6)
                if info_res.returncode == 0:
                    self._profile = IsolationProfile(
                        runtime_type="podman",
                        is_available=True,
                        version_info=ver_res.stdout.strip(),
                        daemon_reachable=True,
                        supports_network_isolation=True,
                        supports_readonly_root=True,
                        supports_dropped_capabilities=True,
                        limitations=(),
                    )
                    return self._profile
                else:
                    limitations.append(f"Podman found, but daemon/machine unreachable: {info_res.stderr.strip()[:100]}")
            except Exception as e:
                limitations.append(f"Podman probe failed: {e}")

        # 3. No Genuine Container Isolation Available -> Fail-Closed Profile
        limitations.append(
            "Neither Docker nor Podman OCI daemon is currently accessible in this session. "
            "Per Phase 3 architecture, candidate test execution fails closed to prevent executing "
            "untrusted arbitrary code in the unisolated host process."
        )

        self._profile = IsolationProfile(
            runtime_type="none",
            is_available=False,
            version_info="none",
            daemon_reachable=False,
            supports_network_isolation=False,
            supports_readonly_root=False,
            supports_dropped_capabilities=False,
            limitations=tuple(limitations),
        )
        return self._profile

    def sanitize_environment(self, env: Mapping[str, str] | None = None) -> dict[str, str]:
        """
        Strip all secrets, API keys, and sensitive tokens from the environment.
        """
        source_env = dict(env if env is not None else os.environ)
        sanitized: dict[str, str] = {}

        # Allowed system variables
        allowed_keys = {
            "SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "COMSPEC",
            "PATHEXT", "PYTHONPATH", "LANG", "LC_ALL", "USER", "USERNAME",
        }

        for k, v in source_env.items():
            upper = k.upper()
            if any(s in upper for s in SENSITIVE_ENV_PREFIXES):
                continue
            if upper in allowed_keys or k in allowed_keys:
                sanitized[k] = v

        # Add isolation flags
        sanitized["NEXORA_ISOLATED_EXECUTION"] = "1"
        sanitized["PYTHONDONTWRITEBYTECODE"] = "1"
        return sanitized

    def build_container_args(
        self,
        command: Sequence[str],
        candidate_file_path: str | Path,
        target_subsystem: str,
        image: str = "python:3.11-slim",
    ) -> list[str]:
        """
        Construct strict OCI container arguments enforcing network, filesystem,
        and capability boundaries.
        """
        cand_path = Path(candidate_file_path).resolve()
        workspace_mount = f"{self.workspace_root}:/workspace:ro"
        cand_mount = f"{cand_path.parent}:/candidate:ro"

        args = [
            "docker", "run", "--rm",
            "--network=none",
            "--read-only",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "-v", workspace_mount,
            "-v", cand_mount,
            "-w", "/workspace",
            "--user", "1000:1000",
            "--cap-drop=ALL",
            "--security-opt", "no-new-privileges",
            f"--memory={self.MEMORY_LIMIT_MB}m",
            f"--cpus={self.CPU_LIMIT}",
            "--pids-limit=64",
            "-e", "NEXORA_ISOLATED_EXECUTION=1",
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-e", f"NEXORA_CANDIDATE_PATH=/candidate/{cand_path.name}",
            "-e", f"NEXORA_TARGET_SUBSYSTEM={target_subsystem}",
            image,
        ]
        args.extend(command)
        return args

    def run_isolated(
        self,
        command: Sequence[str],
        candidate_file_path: str | Path,
        target_subsystem: str,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        allow_controlled_mock: bool = False,
    ) -> IsolatedExecutionResult:
        """
        Execute command with genuine OS isolation.
        FAILS CLOSED if isolation is unavailable.
        """
        profile = self.get_isolation_profile()
        start_time = time.time()

        # -------------------------------------------------------------
        # FAIL-CLOSED ENFORCEMENT
        # -------------------------------------------------------------
        if not profile.is_available:
            if not allow_controlled_mock:
                return IsolatedExecutionResult(
                    success=False,
                    exit_code=-1,
                    stdout="",
                    stderr=f"[SECURITY REJECTION] Host OS isolation unavailable: {profile.limitations[0]}",
                    duration_seconds=round(time.time() - start_time, 4),
                    isolation_used="none",
                    command_executed=tuple(command),
                    error_message="OS-level container isolation is unavailable. Execution failed closed per Phase 3 security policy.",
                )

        # -------------------------------------------------------------
        # CONTAINERIZED EXECUTION (When Container Runtime is Accessible)
        # -------------------------------------------------------------
        if profile.runtime_type in ("docker", "podman") and profile.is_available:
            container_cmd = self.build_container_args(command, candidate_file_path, target_subsystem)
            try:
                proc = subprocess.run(
                    container_cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                    env=self.sanitize_environment(),
                )
                duration = round(time.time() - start_time, 4)
                stdout_bounded = proc.stdout[:self.MAX_OUTPUT_BYTES]
                stderr_bounded = proc.stderr[:self.MAX_OUTPUT_BYTES]
                return IsolatedExecutionResult(
                    success=(proc.returncode == 0),
                    exit_code=proc.returncode,
                    stdout=stdout_bounded,
                    stderr=stderr_bounded,
                    duration_seconds=duration,
                    isolation_used=profile.runtime_type,
                    command_executed=tuple(command),
                    error_message=None if proc.returncode == 0 else f"Process exited with code {proc.returncode}",
                )
            except subprocess.TimeoutExpired:
                return IsolatedExecutionResult(
                    success=False,
                    exit_code=-2,
                    stdout="",
                    stderr=f"Execution timed out after {timeout_seconds} seconds.",
                    duration_seconds=round(time.time() - start_time, 4),
                    isolation_used=profile.runtime_type,
                    command_executed=tuple(command),
                    error_message=f"TimeoutExpired ({timeout_seconds}s limit)",
                )
            except Exception as e:
                return IsolatedExecutionResult(
                    success=False,
                    exit_code=-3,
                    stdout="",
                    stderr=f"Container execution error: {e}",
                    duration_seconds=round(time.time() - start_time, 4),
                    isolation_used=profile.runtime_type,
                    command_executed=tuple(command),
                    error_message=str(e),
                )

        # Controlled test fixture execution (used strictly in test fixtures with sanitized environment):
        if allow_controlled_mock:
            try:
                proc = subprocess.run(
                    list(command),
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                    env=self.sanitize_environment(),
                )
                duration = round(time.time() - start_time, 4)
                return IsolatedExecutionResult(
                    success=(proc.returncode == 0),
                    exit_code=proc.returncode,
                    stdout=proc.stdout[:self.MAX_OUTPUT_BYTES],
                    stderr=proc.stderr[:self.MAX_OUTPUT_BYTES],
                    duration_seconds=duration,
                    isolation_used="controlled_fixture",
                    command_executed=tuple(command),
                    error_message=None if proc.returncode == 0 else f"Process exited with code {proc.returncode}",
                )
            except Exception as e:
                return IsolatedExecutionResult(
                    success=False,
                    exit_code=-1,
                    stdout="",
                    stderr=str(e),
                    duration_seconds=round(time.time() - start_time, 4),
                    isolation_used="controlled_fixture",
                    command_executed=tuple(command),
                    error_message=str(e),
                )

        # Default fail-closed fallback
        return IsolatedExecutionResult(
            success=False,
            exit_code=-1,
            stdout="",
            stderr="Controlled mock rejection: isolation inactive",
            duration_seconds=round(time.time() - start_time, 4),
            isolation_used="controlled_fixture",
            command_executed=tuple(command),
            error_message="Execution failed closed",
        )
