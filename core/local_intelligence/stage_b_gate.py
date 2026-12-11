"""
MEREV — Stage B LLM Admission Gate (Adaptive GPU-Aware + Rollbackable Strict 6 GB Policy).

Policies:
  - "strict_6gb" (rollback mode):
      * Available physical RAM >= 6.0 GB
      * Two consecutive qualifying readings at least 5 minutes (300s) apart
      * Preserves 2.5 GB Windows OS reserve
  - "adaptive" (default, evidence-based):
      * Always preserves >= 2.5 GB Windows OS reserve
      * GPU-offloaded path (NVIDIA GPU ONLINE and free VRAM >= 2.2 GB):
        Measured qwen2.5:3b footprint is ~0.74 GB host RAM + ~1.92 GiB VRAM.
        Requires >= 3.75 GB available host RAM (leaving >= 2.50 GB OS reserve + buffer).
      * CPU-only fallback path (no GPU or free VRAM < 2.2 GB):
        Measured qwen2.5:3b CPU footprint is ~1.78 GB host RAM.
        Requires >= 5.0 GB available host RAM (preserving 2.5 GB OS reserve + inference headroom).
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import psutil

STAGE_B_MIN_FREE_RAM_GB = 6.0
STAGE_B_OS_RESERVE_GB = 2.5
STAGE_B_CONSECUTIVE_REQUIRED = 2
STAGE_B_INTERVAL_SECONDS = 300.0
STAGE_B_MAX_LOG_AGE_SECONDS = 1800.0
DEFAULT_STAGE_B_LOG_PATH = Path("architecture_audit/stage_b_readiness_log.jsonl")

ADAPTIVE_GPU_MIN_VRAM_GB = 2.2
ADAPTIVE_GPU_MIN_RAM_GB = 3.75  # 2.50 GB OS reserve + 1.25 GB host RAM/runtime buffer
ADAPTIVE_CPU_MIN_RAM_GB = 5.00  # 2.50 GB OS reserve + 2.50 GB CPU model/inference buffer


@dataclass(frozen=True)
class StageBGateResult:
    ready: bool
    status: str
    reason: str
    ram_available_gb: float
    os_reserve_gb: float
    consecutive_passes: int = 0
    span_seconds: float = 0.0
    policy_mode: str = "adaptive"
    execution_mode: str = "unknown"
    vram_free_gb: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _parse_utc(ts_raw: Any) -> Optional[datetime]:
    if not isinstance(ts_raw, str) or not ts_raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(ts_raw.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _load_log_samples(log_path: Path | str) -> List[Dict[str, Any]]:
    path = Path(log_path)
    if not path.is_file():
        return []
    out: List[Dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        out.append(obj)
                except Exception:
                    continue
    except Exception:
        return []
    return out


def _probe_gpu_vram() -> tuple[bool, Optional[float]]:
    try:
        from core.local_intelligence.hardware_monitor import HardwareMonitor

        hw = HardwareMonitor.probe_hardware(use_cache=True)
        gpu_ok = bool(hw.gpu_detected and hw.gpu_status == "ONLINE")
        return gpu_ok, hw.vram_free_gb
    except Exception:
        return False, None


def evaluate_stage_b_gate(
    ram_available_gb: Optional[float] = None,
    os_reserve_gb: float = STAGE_B_OS_RESERVE_GB,
    log_path: Path | str = DEFAULT_STAGE_B_LOG_PATH,
    samples: Optional[Sequence[Dict[str, Any]]] = None,
    now_utc: Optional[datetime] = None,
    policy: Optional[str] = None,
    vram_free_gb: Optional[float] = None,
    gpu_online: Optional[bool] = None,
) -> StageBGateResult:
    """
    Evaluate whether local LLM inference is admitted under Stage B policy.
    Supports rollback to 'strict_6gb' via parameter or MEREV_STAGE_B_POLICY=strict_6gb.
    """
    policy_mode = (policy or os.environ.get("MEREV_STAGE_B_POLICY", "adaptive")).strip().lower()
    if policy_mode not in ("adaptive", "strict_6gb"):
        policy_mode = "adaptive"

    if ram_available_gb is None:
        ram_avail = round(psutil.virtual_memory().available / (1024 ** 3), 2)
    else:
        ram_avail = round(float(ram_available_gb), 2)

    reserve_gb = round(float(os_reserve_gb), 2)
    if reserve_gb < STAGE_B_OS_RESERVE_GB:
        return StageBGateResult(
            ready=False,
            status="blocked_stage_b_os_reserve",
            reason=(
                f"Stage B blocked: OS reserve {reserve_gb:.2f} GB is below "
                f"required {STAGE_B_OS_RESERVE_GB:.2f} GB."
            ),
            ram_available_gb=ram_avail,
            os_reserve_gb=reserve_gb,
            policy_mode=policy_mode,
        )

    # Adaptive GPU-aware path (when policy == 'adaptive' and samples is not explicitly forcing strict log test)
    if policy_mode == "adaptive" and samples is None:
        if gpu_online is None or vram_free_gb is None:
            detected_ok, detected_vram = _probe_gpu_vram()
            if gpu_online is None:
                gpu_online = detected_ok
            if vram_free_gb is None:
                vram_free_gb = detected_vram

        has_gpu_vram = bool(gpu_online and vram_free_gb is not None and float(vram_free_gb) >= ADAPTIVE_GPU_MIN_VRAM_GB)
        if has_gpu_vram:
            required_ram = max(reserve_gb + 1.25, ADAPTIVE_GPU_MIN_RAM_GB)
            if ram_avail >= required_ram:
                return StageBGateResult(
                    ready=True,
                    status="ready_gpu_offload",
                    reason=(
                        f"Adaptive Stage B ready (GPU offload): {ram_avail:.2f} GB host RAM >= "
                        f"{required_ram:.2f} GB and {float(vram_free_gb):.2f} GB free VRAM "
                        f"(OS reserve {reserve_gb:.2f} GB preserved)."
                    ),
                    ram_available_gb=ram_avail,
                    os_reserve_gb=reserve_gb,
                    policy_mode="adaptive",
                    execution_mode="gpu_offload",
                    vram_free_gb=round(float(vram_free_gb), 2),
                )
            return StageBGateResult(
                ready=False,
                status="blocked_stage_b_insufficient_ram",
                reason=(
                    f"Stage B blocked (GPU offload): host RAM {ram_avail:.2f} GB < "
                    f"required {required_ram:.2f} GB (OS reserve {reserve_gb:.2f} GB)."
                ),
                ram_available_gb=ram_avail,
                os_reserve_gb=reserve_gb,
                policy_mode="adaptive",
                execution_mode="gpu_offload",
                vram_free_gb=round(float(vram_free_gb), 2) if vram_free_gb is not None else None,
            )

        # CPU-only fallback requires higher host RAM to protect the 2.5 GB OS reserve
        required_cpu_ram = max(reserve_gb + 2.50, ADAPTIVE_CPU_MIN_RAM_GB)
        if ram_avail >= required_cpu_ram:
            return StageBGateResult(
                ready=True,
                status="ready_cpu_fallback",
                reason=(
                    f"Adaptive Stage B ready (CPU fallback): {ram_avail:.2f} GB host RAM >= "
                    f"{required_cpu_ram:.2f} GB (OS reserve {reserve_gb:.2f} GB preserved)."
                ),
                ram_available_gb=ram_avail,
                os_reserve_gb=reserve_gb,
                policy_mode="adaptive",
                execution_mode="cpu_fallback",
                vram_free_gb=round(float(vram_free_gb), 2) if vram_free_gb is not None else None,
            )
        return StageBGateResult(
            ready=False,
            status="blocked_stage_b_insufficient_ram",
            reason=(
                f"Stage B blocked (CPU fallback): host RAM {ram_avail:.2f} GB < "
                f"required {required_cpu_ram:.2f} GB with insufficient GPU VRAM "
                f"(OS reserve {reserve_gb:.2f} GB preserved)."
            ),
            ram_available_gb=ram_avail,
            os_reserve_gb=reserve_gb,
            policy_mode="adaptive",
            execution_mode="cpu_fallback",
            vram_free_gb=round(float(vram_free_gb), 2) if vram_free_gb is not None else None,
        )

    # Strict 6 GB policy (rollback mode or explicit log-sample verification)
    if ram_avail < STAGE_B_MIN_FREE_RAM_GB:
        return StageBGateResult(
            ready=False,
            status="blocked_stage_b_insufficient_ram",
            reason=(
                f"Stage B blocked: available RAM {ram_avail:.2f} GB is below "
                f"the {STAGE_B_MIN_FREE_RAM_GB:.1f} GB threshold "
                f"(OS reserve {reserve_gb:.2f} GB preserved)."
            ),
            ram_available_gb=ram_avail,
            os_reserve_gb=reserve_gb,
            policy_mode="strict_6gb",
        )

    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    raw_samples = list(samples) if samples is not None else _load_log_samples(log_path)

    recent_parsed: List[tuple[datetime, Dict[str, Any]]] = []
    for item in raw_samples:
        if not isinstance(item, dict):
            continue
        dt = _parse_utc(item.get("timestamp_utc"))
        if dt is None:
            continue
        age_sec = (now - dt).total_seconds()
        if age_sec < -60.0 or age_sec > STAGE_B_MAX_LOG_AGE_SECONDS:
            continue
        recent_parsed.append((dt, item))

    recent_parsed.sort(key=lambda pair: pair[0])

    trailing_pass: List[tuple[datetime, Dict[str, Any]]] = []
    for dt, item in reversed(recent_parsed):
        item_ram = float(item.get("ram_available_gb", 0.0) or 0.0)
        item_reserve = float(item.get("os_reserve_gb", STAGE_B_OS_RESERVE_GB) or 0.0)
        meets_flag = bool(item.get("meets_ram_gate", item_ram >= STAGE_B_MIN_FREE_RAM_GB))
        if meets_flag and item_ram >= STAGE_B_MIN_FREE_RAM_GB and item_reserve >= STAGE_B_OS_RESERVE_GB:
            trailing_pass.append((dt, item))
        else:
            break

    trailing_pass.reverse()
    if len(trailing_pass) < STAGE_B_CONSECUTIVE_REQUIRED:
        return StageBGateResult(
            ready=False,
            status="blocked_stage_b_unverified_stability",
            reason=(
                f"Stage B blocked: {len(trailing_pass)}/{STAGE_B_CONSECUTIVE_REQUIRED} "
                f"recent consecutive >= {STAGE_B_MIN_FREE_RAM_GB:.1f} GB readings found."
            ),
            ram_available_gb=ram_avail,
            os_reserve_gb=reserve_gb,
            consecutive_passes=len(trailing_pass),
            span_seconds=0.0,
            policy_mode="strict_6gb",
        )

    span_seconds = (trailing_pass[-1][0] - trailing_pass[0][0]).total_seconds()
    if span_seconds < STAGE_B_INTERVAL_SECONDS:
        return StageBGateResult(
            ready=False,
            status="blocked_stage_b_unverified_stability",
            reason=(
                f"Stage B blocked: qualifying readings span {span_seconds:.1f}s, "
                f"below required {STAGE_B_INTERVAL_SECONDS:.0f}s (5 minutes)."
            ),
            ram_available_gb=ram_avail,
            os_reserve_gb=reserve_gb,
            consecutive_passes=len(trailing_pass),
            span_seconds=round(span_seconds, 1),
            policy_mode="strict_6gb",
        )

    return StageBGateResult(
        ready=True,
        status="ready_for_stage_b",
        reason=(
            f"Stage B ready: available RAM {ram_avail:.2f} GB >= {STAGE_B_MIN_FREE_RAM_GB:.1f} GB "
            f"with {len(trailing_pass)} consecutive qualifying readings over {span_seconds:.1f}s."
        ),
        ram_available_gb=ram_avail,
        os_reserve_gb=reserve_gb,
        consecutive_passes=len(trailing_pass),
        span_seconds=round(span_seconds, 1),
        policy_mode="strict_6gb",
    )
