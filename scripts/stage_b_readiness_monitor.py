"""
MEREV v0.1 — Non-Invasive Stage B Readiness Monitor.

Checks available physical RAM, GPU VRAM, disk space, and local Ollama HTTP reachability
without starting/stopping processes, modifying Windows settings, or killing user apps.

Readiness Criterion:
  - Available physical RAM >= 6.0 GB (preserving 2.5 GB OS reserve)
  - Held for at least 2 consecutive checks, 5 minutes (300s) apart.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import psutil

DEFAULT_MIN_FREE_RAM_GB = 6.0
DEFAULT_OS_RESERVE_GB = 2.5
DEFAULT_CONSECUTIVE_REQUIRED = 2
DEFAULT_INTERVAL_SECONDS = 300.0
DEFAULT_LOG_PATH = Path("architecture_audit/stage_b_readiness_log.jsonl")


@dataclass(frozen=True)
class ReadinessSample:
    timestamp_utc: str
    monotonic_ts: float
    ram_total_gb: float
    ram_available_gb: float
    ram_usage_pct: float
    os_reserve_gb: float
    system_headroom_gb: float
    disk_d_free_gb: Optional[float]
    disk_c_free_gb: Optional[float]
    gpu_detected: bool
    gpu_name: Optional[str]
    vram_total_mb: Optional[float]
    vram_free_mb: Optional[float]
    ollama_reachable: bool
    ollama_models_count: int
    meets_ram_gate: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def probe_gpu_non_invasive() -> Dict[str, Any]:
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
        if res.returncode == 0 and res.stdout.strip():
            parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 3:
                return {
                    "gpu_detected": True,
                    "gpu_name": parts[0],
                    "vram_total_mb": round(float(parts[1]), 1),
                    "vram_free_mb": round(float(parts[2]), 1),
                }
    except Exception:
        pass
    return {"gpu_detected": False, "gpu_name": None, "vram_total_mb": None, "vram_free_mb": None}


def probe_ollama_http_non_invasive(endpoint: str = "http://127.0.0.1:11434") -> Dict[str, Any]:
    """Strictly read-only HTTP check; never launches Ollama."""
    try:
        req = urllib.request.Request(f"{endpoint.rstrip('/')}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status == 200:
                data = json.loads(resp.read(256_000).decode("utf-8", errors="replace"))
                models = data.get("models", []) if isinstance(data, dict) else []
                return {"reachable": True, "models_count": len(models)}
    except Exception:
        pass
    return {"reachable": False, "models_count": 0}


def collect_readiness_sample(
    min_free_ram_gb: float = DEFAULT_MIN_FREE_RAM_GB,
    os_reserve_gb: float = DEFAULT_OS_RESERVE_GB,
    gpu_probe_fn: Callable[[], Dict[str, Any]] = probe_gpu_non_invasive,
    ollama_probe_fn: Callable[[], Dict[str, Any]] = probe_ollama_http_non_invasive,
) -> ReadinessSample:
    vm = psutil.virtual_memory()
    ram_total_gb = round(vm.total / (1024 ** 3), 2)
    ram_avail_gb = round(vm.available / (1024 ** 3), 2)
    headroom_gb = round(max(0.0, ram_avail_gb - os_reserve_gb), 2)

    disk_d = None
    disk_c = None
    try:
        disk_d = round(shutil.disk_usage("D:\\").free / (1024 ** 3), 2)
    except Exception:
        pass
    try:
        disk_c = round(shutil.disk_usage("C:\\").free / (1024 ** 3), 2)
    except Exception:
        pass

    gpu = gpu_probe_fn()
    ol = ollama_probe_fn()

    return ReadinessSample(
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        monotonic_ts=time.monotonic(),
        ram_total_gb=ram_total_gb,
        ram_available_gb=ram_avail_gb,
        ram_usage_pct=round(float(vm.percent), 1),
        os_reserve_gb=os_reserve_gb,
        system_headroom_gb=headroom_gb,
        disk_d_free_gb=disk_d,
        disk_c_free_gb=disk_c,
        gpu_detected=bool(gpu.get("gpu_detected")),
        gpu_name=gpu.get("gpu_name"),
        vram_total_mb=gpu.get("vram_total_mb"),
        vram_free_mb=gpu.get("vram_free_mb"),
        ollama_reachable=bool(ol.get("reachable")),
        ollama_models_count=int(ol.get("models_count", 0)),
        meets_ram_gate=ram_avail_gb >= min_free_ram_gb,
    )


class StageBReadinessMonitor:
    """Tracks consecutive >=6.0 GB readiness checks separated by >=5 minutes."""

    STAGE_B_SEQUENCE = [
        "1. Start headless Ollama: Start-Process -WindowStyle Hidden ollama serve",
        "2. Verify local models: ollama list (confirm qwen2.5:3b present)",
        "3. Run automated acceptance: python scripts/merev_v01_acceptance.py",
        "4. Record live RSS/VRAM and update MEREV_V01_RELEASE_GATE_REPORT.md",
    ]

    def __init__(
        self,
        min_free_ram_gb: float = DEFAULT_MIN_FREE_RAM_GB,
        os_reserve_gb: float = DEFAULT_OS_RESERVE_GB,
        consecutive_required: int = DEFAULT_CONSECUTIVE_REQUIRED,
        interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
        log_path: Path | str = DEFAULT_LOG_PATH,
        sample_fn: Optional[Callable[[], ReadinessSample]] = None,
    ) -> None:
        self.min_free_ram_gb = float(min_free_ram_gb)
        self.os_reserve_gb = float(os_reserve_gb)
        self.consecutive_required = max(2, int(consecutive_required))
        self.interval_seconds = max(0.0, float(interval_seconds))
        self.log_path = Path(log_path)
        self._sample_fn = sample_fn or (
            lambda: collect_readiness_sample(
                min_free_ram_gb=self.min_free_ram_gb,
                os_reserve_gb=self.os_reserve_gb,
            )
        )
        self._stop_event = threading.Event()
        self._passing_samples: List[ReadinessSample] = []

    def stop(self) -> None:
        self._stop_event.set()

    def _record_sample(self, sample: ReadinessSample) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(sample.to_dict()) + "\n")

    def step(self) -> Dict[str, Any]:
        sample = self._sample_fn()
        self._record_sample(sample)

        if not sample.meets_ram_gate:
            self._passing_samples.clear()
            return {
                "ready": False,
                "status": "BLOCKED_INSUFFICIENT_RAM",
                "consecutive_passes": 0,
                "sample": sample.to_dict(),
            }

        if self._passing_samples:
            elapsed = sample.monotonic_ts - self._passing_samples[0].monotonic_ts
            if elapsed < self.interval_seconds and len(self._passing_samples) + 1 >= self.consecutive_required:
                # Keep tracking until full interval elapsed
                self._passing_samples.append(sample)
                return {
                    "ready": False,
                    "status": "WAITING_INTERVAL",
                    "consecutive_passes": len(self._passing_samples),
                    "elapsed_seconds": round(elapsed, 1),
                    "sample": sample.to_dict(),
                }

        self._passing_samples.append(sample)
        if len(self._passing_samples) >= self.consecutive_required:
            span = self._passing_samples[-1].monotonic_ts - self._passing_samples[0].monotonic_ts
            if span >= self.interval_seconds:
                return {
                    "ready": True,
                    "status": "READY_FOR_STAGE_B",
                    "consecutive_passes": len(self._passing_samples),
                    "span_seconds": round(span, 1),
                    "stage_b_sequence": list(self.STAGE_B_SEQUENCE),
                    "sample": sample.to_dict(),
                }

        return {
            "ready": False,
            "status": "FIRST_PASS_RECORDED",
            "consecutive_passes": len(self._passing_samples),
            "sample": sample.to_dict(),
        }

    def run(self, max_checks: Optional[int] = None) -> Dict[str, Any]:
        checks = 0
        last_result: Dict[str, Any] = {"ready": False, "status": "CANCELLED"}
        while not self._stop_event.is_set():
            last_result = self.step()
            checks += 1
            if last_result.get("ready"):
                return last_result
            if max_checks is not None and checks >= max_checks:
                return last_result
            if self._stop_event.wait(timeout=self.interval_seconds):
                return {"ready": False, "status": "CANCELLED", "last_sample": last_result.get("sample")}
        return {"ready": False, "status": "CANCELLED"}


def main() -> int:
    parser = argparse.ArgumentParser(description="MEREV Stage B Non-Invasive Readiness Monitor")
    parser.add_argument("--once", action="store_true", help="Run a single readiness check and exit")
    parser.add_argument("--interval-seconds", type=float, default=DEFAULT_INTERVAL_SECONDS)
    parser.add_argument("--min-ram-gb", type=float, default=DEFAULT_MIN_FREE_RAM_GB)
    args = parser.parse_args()

    monitor = StageBReadinessMonitor(
        min_free_ram_gb=args.min_ram_gb,
        interval_seconds=args.interval_seconds,
    )
    try:
        result = monitor.run(max_checks=1 if args.once else None)
    except KeyboardInterrupt:
        monitor.stop()
        result = {"ready": False, "status": "CANCELLED"}
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
