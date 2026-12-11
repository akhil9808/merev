"""
MEREV Local-Only Intelligence Architecture — Local Model Discovery & Lifecycle.

Phase 4.5 Deliverable:
Reliable local model discovery, health monitoring, running model inspection,
and model loading/unloading resource management.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import socket
import time
from typing import Any, Dict, List, Optional
import urllib.request
import urllib.error

from config.platform_environment import get_ollama_api_base
from core.local_intelligence.privacy_boundary import validate_local_endpoint


@dataclass(frozen=True)
class LocalModelInfo:
    """Metadata for an installed local model."""
    name: str
    backend: str
    size_bytes: int = 0
    size_gb: float = 0.0
    parameter_size: str = ""
    family: str = ""
    format: str = ""
    capabilities: tuple[str, ...] = ("general",)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["capabilities"] = list(self.capabilities)
        return d


@dataclass(frozen=True)
class RunningModelInfo:
    """Metadata for a currently loaded model in memory."""
    name: str
    backend: str
    size_vram_bytes: int = 0
    size_vram_gb: float = 0.0
    expires_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LocalBackendStatus:
    """Health and status report for a local inference backend."""
    backend_id: str
    backend_name: str
    endpoint: str
    is_local_compliant: bool
    reachable: bool
    latency_ms: float = 0.0
    installed_models: list[LocalModelInfo] = field(default_factory=list)
    running_models: list[RunningModelInfo] = field(default_factory=list)
    error_message: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend_id": self.backend_id,
            "backend_name": self.backend_name,
            "endpoint": self.endpoint,
            "is_local_compliant": self.is_local_compliant,
            "reachable": self.reachable,
            "latency_ms": self.latency_ms,
            "installed_models": [m.to_dict() for m in self.installed_models],
            "running_models": [m.to_dict() for m in self.running_models],
            "error_message": self.error_message,
        }


def _infer_capabilities(model_name: str, param_size: str = "") -> tuple[str, ...]:
    """Classify model capabilities based on model name and size."""
    caps = ["general"]
    lower = model_name.lower()
    
    if any(k in lower for k in ("coder", "code", "dev", "starcoder")):
        caps.append("coding")
    if any(k in lower for k in ("r1", "qwq", "deepseek-r1", "reason", "math")):
        caps.append("reasoning")
    elif any(k in lower for k in ("7b", "8b", "14b", "32b", "70b")):
        caps.append("reasoning")
    if any(k in lower for k in ("0.5b", "1b", "2b", "mini", "smollm", "tiny")):
        caps.append("fast_chat")
    
    return tuple(dict.fromkeys(caps))


class LocalModelDiscovery:
    """
    Scanner and lifecycle coordinator for local model backends.
    """

    DEFAULT_OLLAMA_ENDPOINT = "http://127.0.0.1:11434"
    DEFAULT_LOCAL_OPENAI_ENDPOINTS = (
        "http://127.0.0.1:8080/v1",   # llama.cpp server
        "http://127.0.0.1:1234/v1",   # LM Studio
        "http://127.0.0.1:5000/v1",   # LocalAI
    )

    @staticmethod
    def _is_port_open(host: str, port: int, timeout: float = 1.0) -> bool:
        """Fast TCP check to prevent HTTP connection hanging."""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            sock.close()
            return result == 0
        except Exception:
            return False

    @classmethod
    def probe_ollama(cls, endpoint: Optional[str] = None) -> LocalBackendStatus:
        """
        Probe local Ollama daemon for reachability, models, and loaded state.
        """
        base = endpoint or get_ollama_api_base().strip() or cls.DEFAULT_OLLAMA_ENDPOINT
        if base.endswith("/"):
            base = base[:-1]

        # Enforce local-only invariant
        validate_local_endpoint(base)

        status = LocalBackendStatus(
            backend_id="ollama",
            backend_name="Ollama (Local Daemon)",
            endpoint=base,
            is_local_compliant=True,
            reachable=False,
        )

        host = "127.0.0.1"
        port = 11434
        if "://" in base:
            netloc = base.split("://", 1)[1].split("/")[0]
            if ":" in netloc:
                parts = netloc.split(":")
                host = parts[0]
                try:
                    port = int(parts[1])
                except ValueError:
                    port = 11434
            else:
                host = netloc

        if not cls._is_port_open(host, port, timeout=1.0):
            status.error_message = f"Ollama daemon not reachable at {host}:{port}. Run 'ollama serve' to start."
            return status

        # Fetch installed tags
        t0 = time.time()
        try:
            req = urllib.request.Request(
                f"{base}/api/tags",
                headers={"User-Agent": "MEREV-Discovery/1.0"}
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                elapsed = round((time.time() - t0) * 1000, 2)
                status.latency_ms = elapsed
                if resp.status == 200:
                    status.reachable = True
                    data = json.loads(resp.read().decode("utf-8"))
                    raw_models = data.get("models", [])
                    for m in raw_models:
                        name = m.get("name", "")
                        size_b = m.get("size", 0)
                        details = m.get("details", {})
                        param_sz = details.get("parameter_size", "")
                        family = details.get("family", "")
                        fmt = details.get("format", "")
                        caps = _infer_capabilities(name, param_sz)

                        status.installed_models.append(
                            LocalModelInfo(
                                name=name,
                                backend="ollama",
                                size_bytes=size_b,
                                size_gb=round(size_b / (1024 ** 3), 2),
                                parameter_size=param_sz,
                                family=family,
                                format=fmt,
                                capabilities=caps,
                            )
                        )
        except Exception as exc:
            status.reachable = False
            status.error_message = f"Error querying Ollama tags: {exc}"
            return status

        # Fetch running/loaded models via /api/ps
        try:
            req_ps = urllib.request.Request(
                f"{base}/api/ps",
                headers={"User-Agent": "MEREV-Discovery/1.0"}
            )
            with urllib.request.urlopen(req_ps, timeout=3.0) as resp_ps:
                if resp_ps.status == 200:
                    data_ps = json.loads(resp_ps.read().decode("utf-8"))
                    for rm in data_ps.get("models", []):
                        vram_b = rm.get("size_vram", 0)
                        status.running_models.append(
                            RunningModelInfo(
                                name=rm.get("name", ""),
                                backend="ollama",
                                size_vram_bytes=vram_b,
                                size_vram_gb=round(vram_b / (1024 ** 3), 2),
                                expires_at=str(rm.get("expires_at", "")),
                            )
                        )
        except Exception:
            pass

        return status

    @classmethod
    def probe_local_openai(cls, endpoint: str) -> LocalBackendStatus:
        """
        Probe a local OpenAI-compatible endpoint (llama.cpp server, LM Studio, etc.).
        """
        # Enforce local-only invariant
        validate_local_endpoint(endpoint)

        clean_endpoint = endpoint.rstrip("/")
        status = LocalBackendStatus(
            backend_id="local_openai",
            backend_name="Local OpenAI-Compatible Server",
            endpoint=clean_endpoint,
            is_local_compliant=True,
            reachable=False,
        )

        # Parse host and port
        host = "127.0.0.1"
        port = 8080
        if "://" in clean_endpoint:
            netloc = clean_endpoint.split("://", 1)[1].split("/")[0]
            if ":" in netloc:
                parts = netloc.split(":")
                host = parts[0]
                try:
                    port = int(parts[1])
                except ValueError:
                    pass

        if not cls._is_port_open(host, port, timeout=0.3):
            status.error_message = f"Local endpoint not listening at {host}:{port}."
            return status

        t0 = time.time()
        try:
            req = urllib.request.Request(
                f"{clean_endpoint}/models",
                headers={"User-Agent": "MEREV-Discovery/1.0"}
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                elapsed = round((time.time() - t0) * 1000, 2)
                status.latency_ms = elapsed
                if resp.status == 200:
                    status.reachable = True
                    data = json.loads(resp.read().decode("utf-8"))
                    raw_models = data.get("data", [])
                    for m in raw_models:
                        name = m.get("id", "")
                        caps = _infer_capabilities(name)
                        status.installed_models.append(
                            LocalModelInfo(
                                name=name,
                                backend="local_openai",
                                capabilities=caps,
                            )
                        )
        except Exception as exc:
            status.reachable = False
            status.error_message = f"Error querying local models: {exc}"

        return status

    @classmethod
    def unload_ollama_model(cls, model_name: str, endpoint: Optional[str] = None) -> bool:
        """
        Unload a model from Ollama memory to immediately free RAM/VRAM.
        Sends keep_alive: 0 to /api/generate.
        """
        base = endpoint or get_ollama_api_base().strip() or cls.DEFAULT_OLLAMA_ENDPOINT
        validate_local_endpoint(base)
        base = base.rstrip("/")

        try:
            payload = json.dumps({"model": model_name, "keep_alive": 0}).encode("utf-8")
            req = urllib.request.Request(
                f"{base}/api/generate",
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "MEREV-Discovery/1.0"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                return resp.status == 200
        except Exception:
            return False

    @classmethod
    def discover_all_local_backends(cls) -> list[LocalBackendStatus]:
        """
        Discover and probe all known local backends.
        """
        backends: list[LocalBackendStatus] = []

        # 1. Ollama probe
        ollama_status = cls.probe_ollama()
        backends.append(ollama_status)

        # 2. Local OpenAI-compatible probes
        for ep in cls.DEFAULT_LOCAL_OPENAI_ENDPOINTS:
            status = cls.probe_local_openai(ep)
            if status.reachable:
                backends.append(status)

        return backends


__all__ = [
    "LocalModelInfo",
    "RunningModelInfo",
    "LocalBackendStatus",
    "LocalModelDiscovery",
]
