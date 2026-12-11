"""
MEREV AI Operating System — Local Model Manager & Benchmarking.

Phase 4.7 Deliverable:
Provides model catalog inspection, active model selection, memory-aware unloading,
real benchmarking (latency, tok/s), and resource protection across the 12 installed models.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, List, Optional
import urllib.request
import urllib.error

from core.local_intelligence.hardware_monitor import HardwareMetrics, HardwareMonitor
from core.local_intelligence.privacy_boundary import validate_local_endpoint


_CONFIG_PATH = Path("config/config.json")
_DEFAULT_OLLAMA_ENDPOINT = "http://127.0.0.1:11434"
DEFAULT_KEEP_ALIVE = "2m"
PRESSURE_KEEP_ALIVE = "30s"
SURVIVAL_KEEP_ALIVE = 0


class ModelLifecycleState(str, Enum):
    UNLOADED = "unloaded"
    LOADING = "loading"
    ACTIVE = "active"
    IDLE = "idle"
    MEMORY_PRESSURE = "memory_pressure"
    UNLOADING = "unloading"
    FAILED = "failed"


def resolve_ollama_runtime_options(
    *,
    model: str = "qwen2.5:3b",
    hardware: Optional[HardwareMetrics] = None,
    gpu_offload: str | int = "auto",
    keep_alive: Optional[str | int] = None,
    num_ctx: Optional[int] = None,
    num_thread: int = 8,
    min_vram_gb: float = 1.5,
) -> dict[str, Any]:
    """
    Resolve Ollama runtime options and retention policy from host hardware.

    - Uses Ollama's automatic GPU layer offloading (omits `num_gpu`) when an
      NVIDIA GPU is ONLINE and free VRAM meets `min_vram_gb`.
    - Falls back safely to local CPU (`num_gpu: 0`) when GPU is unavailable,
      VRAM is insufficient, or `gpu_offload == "cpu"` / `0`.
    - Replaces 24h pinning with configurable idle retention (`2m` default,
      shortened under memory pressure).
    """
    hw = hardware or HardwareMonitor.probe_hardware()
    under_pressure = hw.ram_available_gb < 4.0 or hw.ram_usage_pct >= 85.0
    critical_pressure = hw.ram_available_gb < 2.5 or hw.ram_usage_pct >= 92.0

    budget_profile = None
    try:
        from core.runtime.resource_lifecycle import get_lifecycle_registry

        ctrl = get_lifecycle_registry().get_budget_controller()
        if ctrl is not None and callable(getattr(ctrl, "get_profile", None)):
            budget_profile = ctrl.get_profile()
    except Exception:
        budget_profile = None

    # 1. Resolve keep_alive
    if keep_alive is not None:
        resolved_keep_alive: str | int = keep_alive
    elif critical_pressure:
        resolved_keep_alive = SURVIVAL_KEEP_ALIVE
    elif under_pressure:
        resolved_keep_alive = PRESSURE_KEEP_ALIVE
    elif budget_profile is not None:
        resolved_keep_alive = budget_profile.llm_keep_alive
    else:
        resolved_keep_alive = DEFAULT_KEEP_ALIVE

    # 2. Resolve context window (conservative 1536 initial default; reduced under critical pressure)
    if num_ctx is not None:
        resolved_ctx = int(num_ctx)
        context_reason = f"Explicit caller num_ctx={resolved_ctx}."
    elif critical_pressure:
        resolved_ctx = 1024
        context_reason = f"Context reduced to 1024 due to critical host RAM pressure ({hw.ram_available_gb:.2f} GB free)."
    elif under_pressure:
        resolved_ctx = min(1536, int(budget_profile.llm_num_ctx)) if budget_profile is not None else 1536
        context_reason = f"Context capped at {resolved_ctx} due to host RAM pressure ({hw.ram_available_gb:.2f} GB free)."
    elif budget_profile is not None:
        resolved_ctx = min(1536, int(budget_profile.llm_num_ctx))
        context_reason = f"Conservative GPU-safe context {resolved_ctx} from profile {budget_profile.mode.value}."
    else:
        resolved_ctx = 1536
        context_reason = "Conservative GPU-safe default num_ctx=1536."

    options: dict[str, Any] = {
        "num_ctx": resolved_ctx,
        "num_thread": int(num_thread),
    }

    # 3. Resolve GPU offload vs safe CPU fallback
    gpu_ready = (
        bool(hw.gpu_detected)
        and str(hw.gpu_status).upper() == "ONLINE"
        and (hw.vram_free_gb is None or hw.vram_free_gb >= min_vram_gb)
    )
    if isinstance(gpu_offload, int):
        if gpu_offload == 0 or not gpu_ready:
            options["num_gpu"] = 0
            offload_mode = "cpu_fallback" if gpu_offload != 0 else "cpu_forced"
        else:
            options["num_gpu"] = gpu_offload
            offload_mode = "gpu_explicit"
    else:
        mode = str(gpu_offload or "auto").strip().lower()
        if mode == "cpu" or not gpu_ready:
            options["num_gpu"] = 0
            offload_mode = "cpu_forced" if mode == "cpu" else "cpu_fallback"
        else:
            # Omit num_gpu so Ollama 0.40+ auto-offloads layers within available VRAM
            offload_mode = "gpu_auto"

    return {
        "model": model,
        "options": options,
        "keep_alive": resolved_keep_alive,
        "offload_mode": offload_mode,
        "context_reason": context_reason,
        "gpu_detected": hw.gpu_detected,
        "vram_free_gb": hw.vram_free_gb,
        "ram_available_gb": hw.ram_available_gb,
        "memory_pressure": under_pressure,
    }


@dataclass
class ModelBenchmarkResult:
    model_name: str
    tokens_generated: int
    eval_latency_seconds: float
    total_latency_seconds: float
    tokens_per_second: float
    response_sample: str
    memory_tier_fit: str  # "OPTIMAL" | "TIGHT" | "HIGH_RISK"
    timestamp: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LocalModelManager:
    """
    Manages local Ollama model lifecycle, configuration, and benchmarks.
    """

    def __init__(self, endpoint: str = _DEFAULT_OLLAMA_ENDPOINT):
        self.endpoint = endpoint.rstrip("/")
        validate_local_endpoint(self.endpoint)
        self._lifecycle_state: ModelLifecycleState = ModelLifecycleState.UNLOADED
        self._active_loaded_model: Optional[str] = None
        self._last_state_change_at: float = time.time()
        self._last_offload_mode: str = "auto"
        self._register_lifecycle_hook()

    def _register_lifecycle_hook(self) -> None:
        try:
            from core.runtime.resource_lifecycle import (
                ComponentLifecycleHook,
                get_lifecycle_registry,
            )

            get_lifecycle_registry().register(
                ComponentLifecycleHook(
                    name="ollama_llm",
                    estimated_ram_mb=2048.0,
                    is_loaded_fn=lambda: self._lifecycle_state
                    in (ModelLifecycleState.ACTIVE, ModelLifecycleState.IDLE, ModelLifecycleState.MEMORY_PRESSURE),
                    active_ops_fn=lambda: 1 if self._lifecycle_state == ModelLifecycleState.ACTIVE else 0,
                    unload_fn=lambda force=False: (
                        bool(self.unload_all_models().get("success", True))
                        if (force or self._lifecycle_state != ModelLifecycleState.ACTIVE)
                        else False
                    ),
                    shutdown_fn=lambda: self.unload_all_models(),
                    status_fn=self.get_lifecycle_status,
                )
            )
        except Exception:
            pass

    def set_lifecycle_state(
        self,
        state: ModelLifecycleState,
        model_name: Optional[str] = None,
        offload_mode: Optional[str] = None,
    ) -> None:
        self._lifecycle_state = state
        if model_name is not None:
            self._active_loaded_model = model_name
        if offload_mode is not None:
            self._last_offload_mode = offload_mode
        self._last_state_change_at = time.time()

    def get_lifecycle_status(self) -> dict[str, Any]:
        return {
            "state": self._lifecycle_state.value,
            "active_model": self._active_loaded_model,
            "offload_mode": self._last_offload_mode,
            "updated_at": self._last_state_change_at,
        }

    def get_catalog(self) -> list[dict[str, Any]]:
        """
        Discover installed models and classify their parameter class and memory suitability.
        """
        hw = HardwareMonitor.probe_hardware()
        free_ram_gb = hw.ram_available_gb

        active_model = self.get_active_model()
        url = f"{self.endpoint}/api/tags"

        models: list[dict[str, Any]] = []
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MEREV-ModelManager/1.0"})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for m in data.get("models", []):
                    name = m.get("name", "")
                    size_bytes = m.get("size", 0)
                    size_gb = round(size_bytes / (1024 ** 3), 2)
                    details = m.get("details", {})
                    family = details.get("family", "")
                    param_size = details.get("parameter_size", "")

                    # Classify suitability against available RAM
                    if size_gb > free_ram_gb * 0.9:
                        suitability = "HIGH_RISK"
                        note = "Model size exceeds safe available RAM. Paging may occur."
                    elif size_gb > free_ram_gb * 0.5:
                        suitability = "TIGHT"
                        note = "Will consume significant available memory."
                    else:
                        suitability = "OPTIMAL"
                        note = "Fits comfortably in available memory."

                    models.append({
                        "name": name,
                        "size_bytes": size_bytes,
                        "size_gb": size_gb,
                        "family": family,
                        "parameter_size": param_size,
                        "format": details.get("format", "gguf"),
                        "quantization": details.get("quantization_level", ""),
                        "is_active": (name == active_model),
                        "suitability": suitability,
                        "suitability_note": note,
                    })
        except Exception as exc:
            print(f"[LocalModelManager] Catalog discovery error: {exc}")

        # Fallback to cached catalog if live discovery produced 0 models (e.g. offline/degraded mode)
        if not models:
            cache_file = Path("data/cached_model_catalog.json")
            if cache_file.exists():
                try:
                    with open(cache_file, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    for item in cached:
                        item["is_active"] = (item.get("name") == active_model)
                    models = cached
                except Exception:
                    pass

        return models

    def get_active_model(self) -> str:
        if _CONFIG_PATH.exists():
            try:
                with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    return cfg.get("model", "qwen2.5:3b")
            except Exception:
                pass
        return "qwen2.5:3b"

    def select_active_model(self, model_name: str, unload_others: bool = True) -> dict[str, Any]:
        """
        Set active model in configuration and unload previous models from RAM.
        """
        # Read or create config
        cfg = {}
        if _CONFIG_PATH.exists():
            try:
                with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            except Exception:
                cfg = {}

        old_model = cfg.get("model", "qwen2.5:3b")
        cfg["model"] = model_name
        cfg["provider"] = "ollama"

        _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)

        unloaded = False
        if unload_others:
            running = self.unload_all_models() if old_model != model_name else {"unloaded": []}
            if old_model != model_name and old_model not in running.get("unloaded", []):
                unloaded = self.unload_model(old_model)
            else:
                unloaded = bool(running.get("unloaded"))

        return {
            "previous_model": old_model,
            "active_model": model_name,
            "previous_unloaded": unloaded,
            "status": "SUCCESS",
        }

    def preload_model(
        self,
        model_name: str = "qwen2.5:3b",
        keep_alive: Optional[str | int] = None,
        gpu_offload: str | int = "auto",
    ) -> bool:
        """
        Preload model using hardware-aware GPU offload and bounded retention.
        Falls back to CPU when GPU is unavailable or VRAM is insufficient.
        """
        resolved = resolve_ollama_runtime_options(
            model=model_name,
            gpu_offload=gpu_offload,
            keep_alive=keep_alive,
        )
        self.set_lifecycle_state(ModelLifecycleState.LOADING, model_name, resolved["offload_mode"])
        url = f"{self.endpoint}/api/generate"
        payload = {
            "model": model_name,
            "keep_alive": resolved["keep_alive"],
            "options": resolved["options"],
        }
        try:
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                ok = resp.status == 200
                self.set_lifecycle_state(
                    ModelLifecycleState.IDLE if ok else ModelLifecycleState.FAILED,
                    model_name,
                    resolved["offload_mode"],
                )
                return ok
        except Exception:
            self.set_lifecycle_state(ModelLifecycleState.FAILED, model_name, resolved["offload_mode"])
            return False

    def unload_model(self, model_name: str) -> bool:
        """
        Instruct Ollama to evict model from RAM/VRAM immediately by setting keep_alive to 0.
        """
        self.set_lifecycle_state(ModelLifecycleState.UNLOADING, model_name)
        url = f"{self.endpoint}/api/generate"
        payload = {
            "model": model_name,
            "keep_alive": 0,
        }
        try:
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                ok = resp.status == 200
                if ok:
                    self.set_lifecycle_state(ModelLifecycleState.UNLOADED, None)
                return ok
        except Exception:
            self.set_lifecycle_state(ModelLifecycleState.FAILED, model_name)
            return False

    def unload_after_heavy_task(self, model_name: Optional[str] = None) -> dict[str, Any]:
        """Unload model after heavy work if host RAM is under pressure."""
        hw = HardwareMonitor.probe_hardware()
        if hw.ram_available_gb >= 4.0 and hw.ram_usage_pct < 85.0:
            return {"unloaded": [], "skipped": True, "reason": "sufficient_headroom"}
        if model_name:
            ok = self.unload_model(model_name)
            return {"unloaded": [model_name] if ok else [], "skipped": False}
        return self.unload_all_models()

    def unload_all_models(self) -> dict[str, Any]:
        """
        Check currently running models and unload all to reclaim RAM.
        """
        url = f"{self.endpoint}/api/ps"
        unloaded_list = []
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MEREV-ModelManager/1.0"})
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for m in data.get("models", []):
                    m_name = m.get("name")
                    if m_name and self.unload_model(m_name):
                        unloaded_list.append(m_name)
        except Exception as exc:
            return {"unloaded": unloaded_list, "error": str(exc)}

        return {"unloaded": unloaded_list, "count": len(unloaded_list)}

    def benchmark_model(self, model_name: str, num_tokens: int = 25) -> ModelBenchmarkResult:
        """
        Execute a controlled benchmark measuring TTFT and generation speed.
        """
        prompt = "Explain in one concise sentence why offline local AI models protect user sovereignty."
        url = f"{self.endpoint}/api/generate"
        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_predict": num_tokens,
                "temperature": 0.2,
            },
        }

        t0 = time.perf_counter()
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=60.0) as resp:
            total_duration = time.perf_counter() - t0
            raw_res = json.loads(resp.read().decode("utf-8"))

        eval_count = raw_res.get("eval_count", 0)
        eval_duration_sec = (raw_res.get("eval_duration", 1) or 1) / 1e9
        tok_sec = round(eval_count / eval_duration_sec, 2) if eval_duration_sec > 0 else 0.0

        hw = HardwareMonitor.probe_hardware()
        free_ram = hw.ram_available_gb

        # Check memory fit
        models = self.get_catalog()
        target_info = next((m for m in models if m["name"] == model_name), None)
        size_gb = target_info["size_gb"] if target_info else 2.0

        if size_gb > free_ram * 0.8:
            tier_fit = "HIGH_RISK"
        elif size_gb > free_ram * 0.5:
            tier_fit = "TIGHT"
        else:
            tier_fit = "OPTIMAL"

        return ModelBenchmarkResult(
            model_name=model_name,
            tokens_generated=eval_count,
            eval_latency_seconds=round(eval_duration_sec, 3),
            total_latency_seconds=round(total_duration, 3),
            tokens_per_second=tok_sec,
            response_sample=raw_res.get("response", "").strip()[:100],
            memory_tier_fit=tier_fit,
            timestamp=time.time(),
        )


_global_model_manager: Optional[LocalModelManager] = None


def get_local_model_manager() -> LocalModelManager:
    global _global_model_manager
    if _global_model_manager is None:
        _global_model_manager = LocalModelManager()
    return _global_model_manager
