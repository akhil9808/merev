"""
MEREV Local-Only Intelligence Architecture — Hardware & Resource Monitor.

Phase 4.5 Deliverable:
Inspects real machine hardware (CPU, RAM, GPU/VRAM) to provide hardware-aware
model selection, capacity tiering, and live resource telemetry.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
import platform
import subprocess
from typing import Any, List, Optional
import psutil


@dataclass(frozen=True)
class HardwareMetrics:
    """Snapshot of real host hardware resources and capacity tiering."""
    os_name: str
    os_release: str
    architecture: str
    processor: str
    cpu_physical_cores: int
    cpu_logical_cores: int
    cpu_usage_pct: float
    ram_total_gb: float
    ram_available_gb: float
    ram_used_gb: float
    ram_usage_pct: float
    gpu_detected: bool
    gpu_name: Optional[str]
    vram_total_gb: Optional[float]
    vram_free_gb: Optional[float]
    hardware_tier: str
    tier_label: str
    max_recommended_param_size: str
    recommended_models: tuple[str, ...]
    gpu_status: str = "ONLINE"
    physical_hardware_tier: str = "TIER_3_STANDARD"
    operational_hardware_tier: str = "TIER_2_BALANCED"
    all_gpus: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["recommended_models"] = list(self.recommended_models)
        data["all_gpus"] = list(self.all_gpus)
        return data


class HardwareMonitor:
    """
    Hardware inspector and telemetry collector for local model execution.
    """

    _cached_metrics: Optional[HardwareMetrics] = None
    _cached_at: float = 0.0
    _CACHE_TTL_SECONDS: float = 5.0

    @classmethod
    def probe_hardware(cls, use_cache: bool = True) -> HardwareMetrics:
        """
        Inspect the host machine and determine operational capacity.
        """
        import time as _time

        now = _time.monotonic()
        if (
            use_cache
            and cls._cached_metrics is not None
            and (now - cls._cached_at) < cls._CACHE_TTL_SECONDS
        ):
            return cls._cached_metrics

        cpu_phys = psutil.cpu_count(logical=False) or 1
        cpu_log = psutil.cpu_count(logical=True) or 1
        cpu_pct = psutil.cpu_percent(interval=0.1)

        vmem = psutil.virtual_memory()
        total_gb = round(vmem.total / (1024 ** 3), 2)
        avail_gb = round(vmem.available / (1024 ** 3), 2)
        used_gb = round((vmem.total - vmem.available) / (1024 ** 3), 2)
        ram_pct = vmem.percent

        processor_name = platform.processor()
        if platform.system() == "Windows":
            try:
                import winreg
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                ) as key:
                    val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                    if val and isinstance(val, str) and val.strip():
                        processor_name = val.strip()
            except Exception:
                pass

        gpu_detected = False
        gpu_name = None
        gpu_status = "NOT_FOUND"
        vram_total = None
        vram_free = None
        discovered_gpus: list[str] = []

        # Probe NVIDIA GPU via nvidia-smi if available
        smi_out = ""
        smi_err = ""
        try:
            smi = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            smi_out = (smi.stdout or "").strip()
            smi_err = (smi.stderr or "").strip()
            if smi.returncode == 0 and smi_out:
                lines = smi_out.splitlines()
                if lines:
                    parts = [p.strip() for p in lines[0].split(",")]
                    if len(parts) >= 3:
                        gpu_detected = True
                        gpu_name = parts[0]
                        gpu_status = "ONLINE"
                        vram_total = round(float(parts[1]) / 1024, 2)
                        vram_free = round(float(parts[2]) / 1024, 2)
                        discovered_gpus.append(gpu_name)
        except Exception:
            pass

        # Windows Display Adapter Fallback / Registry Inspection
        if platform.system() == "Windows":
            try:
                import winreg
                base_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_path) as k:
                    for i in range(16):
                        try:
                            sub = winreg.EnumKey(k, i)
                            with winreg.OpenKey(k, sub) as sk:
                                desc, _ = winreg.QueryValueEx(sk, "DriverDesc")
                                if desc and isinstance(desc, str):
                                    d_str = desc.strip()
                                    if d_str and d_str not in discovered_gpus:
                                        discovered_gpus.append(d_str)
                        except OSError:
                            break
            except Exception:
                pass

            # Detect if NVIDIA dGPU is physically installed but in lost / sleeping state
            if not gpu_detected or gpu_status != "ONLINE":
                nvidia_dev = next((g for g in discovered_gpus if "nvidia" in g.lower() or "geforce" in g.lower()), None)
                if nvidia_dev:
                    gpu_detected = True
                    gpu_name = nvidia_dev
                    if "gpu is lost" in (smi_out + smi_err).lower():
                        gpu_status = "DEVICE_LOST"
                    else:
                        gpu_status = "STANDBY"
                    vram_total = 4.0  # RTX 3050 Laptop standard VRAM
                    vram_free = 0.0   # Device is currently not handling allocations
                elif discovered_gpus:
                    gpu_detected = True
                    gpu_name = discovered_gpus[0]
                    gpu_status = "ONLINE"
                    vram_total = 0.5
                    vram_free = 0.5

        # Determine physical capacity tier (based on total installed RAM)
        if total_gb >= 30.0:
            physical_tier = "TIER_4_PERFORMANCE"
        elif total_gb >= 14.0:
            physical_tier = "TIER_3_STANDARD"
        elif total_gb >= 6.0:
            physical_tier = "TIER_2_BALANCED"
        else:
            physical_tier = "TIER_1_MICRO"

        # Determine operational capacity tier (based on available RAM + active VRAM)
        effective_capacity_gb = (vram_free or 0.0) + avail_gb

        if effective_capacity_gb < 3.5:
            operational_tier = "TIER_1_MICRO"
            label = "Micro / Ultra-Lightweight (Low Memory)"
            max_params = "1B"
            models = (
                "qwen2.5:0.5b",
                "llama3.2:1b",
                "smollm2:1.7b",
            )
        elif effective_capacity_gb < 7.0:
            operational_tier = "TIER_2_BALANCED"
            label = "Balanced / Standard Desktop (3B Class)"
            max_params = "3B"
            models = (
                "qwen2.5:3b",
                "phi3:mini",
                "gemma2:2b",
            )
        elif effective_capacity_gb < 14.0:
            operational_tier = "TIER_3_STANDARD"
            label = "Advanced / High Memory (7B-8B Class)"
            max_params = "8B"
            models = (
                "qwen2.5:7b",
                "llama3.1:8b",
                "mistral:7b",
            )
        else:
            operational_tier = "TIER_4_PERFORMANCE"
            label = "High Performance / Dedicated VRAM (14B+ Class)"
            max_params = "14B+"
            models = (
                "qwen2.5:14b",
                "qwen2.5:32b",
                "command-r",
            )

        metrics = HardwareMetrics(
            os_name=platform.system(),
            os_release=platform.release(),
            architecture=platform.machine(),
            processor=processor_name,
            cpu_physical_cores=cpu_phys,
            cpu_logical_cores=cpu_log,
            cpu_usage_pct=cpu_pct,
            ram_total_gb=total_gb,
            ram_available_gb=avail_gb,
            ram_used_gb=used_gb,
            ram_usage_pct=ram_pct,
            gpu_detected=gpu_detected,
            gpu_name=gpu_name,
            vram_total_gb=vram_total,
            vram_free_gb=vram_free,
            hardware_tier=operational_tier,
            tier_label=label,
            max_recommended_param_size=max_params,
            recommended_models=models,
            gpu_status=gpu_status,
            physical_hardware_tier=physical_tier,
            operational_hardware_tier=operational_tier,
            all_gpus=tuple(discovered_gpus),
        )
        cls._cached_metrics = metrics
        cls._cached_at = _time.monotonic()
        return metrics


__all__ = [
    "HardwareMetrics",
    "HardwareMonitor",
]
