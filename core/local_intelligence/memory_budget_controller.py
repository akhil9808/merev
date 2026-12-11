"""
MEREV Phase 4 — Central Memory Budget Controller.

Single authoritative coordinator that unifies:
  - HardwareMonitor (host RAM, CPU, NVIDIA GPU/VRAM)
  - ComponentLifecycleRegistry (registered heavy subsystems & idle reclamation)
  - Process-tree resource accounting (working set, private committed bytes, subprocesses)
  - Operating profiles (5 GB STANDARD_COMPACT, 4 GB COMPACT, 3 GB RESTRICTED, 2 GB SURVIVAL)
  - Pre-flight admission control, priority scheduling, anti-starvation, and hysteresis
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import psutil

from core.local_intelligence.hardware_monitor import HardwareMetrics, HardwareMonitor
from core.local_intelligence.stage_b_gate import StageBGateResult, evaluate_stage_b_gate
from core.runtime.resource_lifecycle import get_lifecycle_registry

logger = logging.getLogger("merev.memory_budget")


class BudgetMode(str, Enum):
    STANDARD_COMPACT = "STANDARD_COMPACT"  # 5 GB
    COMPACT = "COMPACT"                    # 4 GB
    RESTRICTED = "RESTRICTED"              # 3 GB
    SURVIVAL = "SURVIVAL"                  # 2 GB


class OperationPriority(int, Enum):
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3


_PRIORITY_NAMES = {
    "critical": OperationPriority.CRITICAL,
    "p0": OperationPriority.CRITICAL,
    "high": OperationPriority.HIGH,
    "p1": OperationPriority.HIGH,
    "normal": OperationPriority.NORMAL,
    "p2": OperationPriority.NORMAL,
    "low": OperationPriority.LOW,
    "p3": OperationPriority.LOW,
}


@dataclass(frozen=True)
class BudgetProfileConfig:
    mode: BudgetMode
    budget_gb: float
    max_concurrent_heavy_ops: int
    allow_parallel_light_io: bool
    llm_num_ctx: int
    llm_keep_alive: str
    allow_llm: bool
    allow_background_learning: bool
    allow_embeddings: bool


PROFILE_CONFIGS: Dict[BudgetMode, BudgetProfileConfig] = {
    BudgetMode.STANDARD_COMPACT: BudgetProfileConfig(
        mode=BudgetMode.STANDARD_COMPACT,
        budget_gb=5.0,
        max_concurrent_heavy_ops=1,
        allow_parallel_light_io=True,
        llm_num_ctx=2048,
        llm_keep_alive="5m",
        allow_llm=True,
        allow_background_learning=True,
        allow_embeddings=True,
    ),
    BudgetMode.COMPACT: BudgetProfileConfig(
        mode=BudgetMode.COMPACT,
        budget_gb=4.0,
        max_concurrent_heavy_ops=1,
        allow_parallel_light_io=False,
        llm_num_ctx=1536,
        llm_keep_alive="2m",
        allow_llm=True,
        allow_background_learning=True,
        allow_embeddings=True,
    ),
    BudgetMode.RESTRICTED: BudgetProfileConfig(
        mode=BudgetMode.RESTRICTED,
        budget_gb=3.0,
        max_concurrent_heavy_ops=1,
        allow_parallel_light_io=False,
        llm_num_ctx=1024,
        llm_keep_alive="60s",
        allow_llm=True,
        allow_background_learning=False,
        allow_embeddings=True,
    ),
    BudgetMode.SURVIVAL: BudgetProfileConfig(
        mode=BudgetMode.SURVIVAL,
        budget_gb=2.0,
        max_concurrent_heavy_ops=1,
        allow_parallel_light_io=False,
        llm_num_ctx=512,
        llm_keep_alive="0",
        allow_llm=False,
        allow_background_learning=False,
        allow_embeddings=False,
    ),
}


@dataclass(frozen=True)
class ProcessMemoryRecord:
    pid: int
    name: str
    role: str
    working_set_mb: float
    private_mb: Optional[float]
    attribution_confidence: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ResourceSnapshot:
    timestamp: float
    system_total_ram_gb: float
    system_available_ram_gb: float
    system_ram_usage_pct: float
    merev_working_set_mb: float
    merev_private_committed_mb: Optional[float]
    per_process_memory: Tuple[ProcessMemoryRecord, ...]
    model_allocations_mb: float
    gpu_detected: bool
    gpu_status: str
    vram_total_gb: Optional[float]
    vram_free_gb: Optional[float]
    vram_used_gb: Optional[float]
    active_heavy_operations: Tuple[str, ...]
    idle_unloadable_components: Tuple[str, ...]
    pending_deferred_count: int
    configured_budget_gb: float
    os_reserve_gb: float
    effective_budget_gb: float
    reserved_allocations_mb: float = 0.0
    unmaterialized_reserved_mb: float = 0.0
    remaining_merev_allocation_gb: float = 0.0
    system_headroom_gb: float = 0.0
    admissible_headroom_gb: float = 0.0
    attribution_notes: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["per_process_memory"] = [p.to_dict() for p in self.per_process_memory]
        d["active_heavy_operations"] = list(self.active_heavy_operations)
        d["idle_unloadable_components"] = list(self.idle_unloadable_components)
        d["attribution_notes"] = list(self.attribution_notes)
        return d


@dataclass
class DeferredTask:
    task_id: str
    operation: str
    estimated_ram_mb: float
    estimated_vram_mb: float
    priority: OperationPriority
    deferred_at: float
    reason: str
    callback: Optional[Callable[[], Any]] = None
    requires_llm: bool = False
    requires_gpu: bool = False
    wait_cycles: int = 0


@dataclass(frozen=True)
class AdmissionDecision:
    admitted: bool
    status: str
    reason: str
    mode: str
    reclaimed_components: Tuple[str, ...] = ()
    cpu_fallback_recommended: bool = False
    deferred_task_id: Optional[str] = None
    reservation_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["reclaimed_components"] = list(self.reclaimed_components)
        return d


class MemoryBudgetController:
    """
    Single authoritative memory coordinator for MEREV.
    """

    MIN_BUDGET_GB = 2.0
    MAX_BUDGET_GB = 5.0
    DEFAULT_OS_RESERVE_GB = 2.5
    DEFAULT_RESERVATION_TTL_SECONDS = 300.0

    def __init__(
        self,
        budget_gb: Optional[float] = None,
        os_reserve_gb: Optional[float] = None,
        recovery_window_seconds: float = 30.0,
        starvation_age_seconds: float = 120.0,
        hardware_probe_fn: Optional[Callable[[], HardwareMetrics]] = None,
        process_collector_fn: Optional[Callable[[], Tuple[List[ProcessMemoryRecord], List[str]]]] = None,
        lifecycle_registry: Optional[Any] = None,
        stage_b_gate_fn: Optional[Callable[..., StageBGateResult]] = None,
    ) -> None:
        self._lock = threading.RLock()
        raw_budget = (
            budget_gb
            if budget_gb is not None
            else float(os.environ.get("MEREV_MEMORY_BUDGET_GB", "4.0"))
        )
        self._configured_budget_gb = self._clamp_budget(raw_budget)
        raw_reserve = (
            os_reserve_gb
            if os_reserve_gb is not None
            else float(os.environ.get("MEREV_OS_RESERVE_GB", str(self.DEFAULT_OS_RESERVE_GB)))
        )
        self._os_reserve_gb = max(1.0, min(4.0, float(raw_reserve)))
        self._recovery_window_seconds = max(0.0, float(recovery_window_seconds))
        self._starvation_age_seconds = max(0.01, float(starvation_age_seconds))

        self._hardware_probe_fn = hardware_probe_fn or (
            lambda: HardwareMonitor.probe_hardware(use_cache=True)
        )
        self._process_collector_fn = process_collector_fn or self._collect_process_tree_memory
        self._registry = lifecycle_registry or get_lifecycle_registry()
        self._stage_b_gate_fn = stage_b_gate_fn or evaluate_stage_b_gate

        self._active_heavy_ops: Dict[str, Dict[str, Any]] = {}
        self._deferred_tasks: List[DeferredTask] = []

        self._current_mode: BudgetMode = self._mode_for_budget(self._configured_budget_gb)
        self._last_downgrade_at: float = 0.0
        self._clean_recovery_probes: int = 0

        self._registry.set_budget_controller(self)

    @classmethod
    def _clamp_budget(cls, budget_gb: float) -> float:
        return round(max(cls.MIN_BUDGET_GB, min(cls.MAX_BUDGET_GB, float(budget_gb))), 2)

    @staticmethod
    def _mode_for_budget(budget_gb: float) -> BudgetMode:
        if budget_gb >= 4.75:
            return BudgetMode.STANDARD_COMPACT
        if budget_gb >= 3.5:
            return BudgetMode.COMPACT
        if budget_gb >= 2.5:
            return BudgetMode.RESTRICTED
        return BudgetMode.SURVIVAL

    def set_budget_gb(self, budget_gb: float) -> BudgetMode:
        """Allow user override within safe [2.0, 5.0] GB limits."""
        with self._lock:
            self._configured_budget_gb = self._clamp_budget(budget_gb)
            self._current_mode = self._mode_for_budget(self._configured_budget_gb)
            self._clean_recovery_probes = 0
            return self._current_mode

    def get_profile(self, mode: Optional[BudgetMode] = None) -> BudgetProfileConfig:
        with self._lock:
            target = mode or self._current_mode
            return PROFILE_CONFIGS[target]

    def _collect_process_tree_memory(self) -> Tuple[List[ProcessMemoryRecord], List[str]]:
        """
        Collect working set (RSS) and private committed memory (USS where permitted)
        for current MEREV process and reliably attributed child processes.
        """
        records: List[ProcessMemoryRecord] = []
        notes: List[str] = [
            "Working set (RSS) and private bytes (USS) are reported separately and never summed.",
            "GPU VRAM is tracked independently from host physical RAM.",
        ]

        try:
            root = psutil.Process(os.getpid())
            seen_pids = {root.pid}
            candidates = [(root, "merev_core", "direct_pid")]
            for child in root.children(recursive=True):
                seen_pids.add(child.pid)
                candidates.append((child, "merev_subprocess", "process_tree_child"))
        except Exception as exc:
            notes.append(f"Process-tree inspection partial: {exc}")
            seen_pids = set()
            candidates = []

        # Also check reliably identifiable sibling/service processes (Next.js frontend, Ollama daemon)
        try:
            for proc in psutil.process_iter(["pid", "name", "cmdline"]):
                pid = proc.info.get("pid")
                if not pid or pid in seen_pids:
                    continue
                pname = str(proc.info.get("name") or "").lower()
                cmdline = " ".join(proc.info.get("cmdline") or []).lower()
                if "ollama" in pname:
                    seen_pids.add(pid)
                    candidates.append((proc, "ollama_service", "service_process_match"))
                elif ("node" in pname) and ("nexora-frontend" in cmdline or "next-server" in cmdline or "next start" in cmdline):
                    seen_pids.add(pid)
                    candidates.append((proc, "merev_frontend", "sibling_cmdline_match"))
        except Exception as exc:
            notes.append(f"Sibling/service process scan partial: {exc}")

        notes.append(
            "Unattributed user processes (generic python/node/chrome outside MEREV tree/cmdline) are excluded."
        )

        for proc, role, conf in candidates:
            try:
                with proc.oneshot():
                    name = proc.name()
                    mem_info = proc.memory_info()
                    rss_mb = round(mem_info.rss / (1024 * 1024), 2)
                    private_mb: Optional[float] = None
                    try:
                        full = proc.memory_full_info()
                        if hasattr(full, "uss"):
                            private_mb = round(full.uss / (1024 * 1024), 2)
                    except (psutil.AccessDenied, AttributeError):
                        notes.append(f"Private USS unavailable for PID {proc.pid}; RSS reported only.")
                    records.append(
                        ProcessMemoryRecord(
                            pid=proc.pid,
                            name=name,
                            role=role,
                            working_set_mb=rss_mb,
                            private_mb=private_mb,
                            attribution_confidence=conf,
                        )
                    )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        return records, notes

    def capture_snapshot(self) -> ResourceSnapshot:
        """Capture unified host + MEREV process-tree + component + GPU resource snapshot."""
        hw = self._hardware_probe_fn()
        proc_records, notes = self._process_collector_fn()

        total_ws_mb = round(sum(r.working_set_mb for r in proc_records), 2)
        private_vals = [r.private_mb for r in proc_records if r.private_mb is not None]
        total_priv_mb = round(sum(private_vals), 2) if private_vals else None

        comp_status = self._registry.get_status()
        model_alloc_mb = 0.0
        idle_unloadable: List[str] = []
        for comp_name, info in comp_status.items():
            if info.get("loaded"):
                model_alloc_mb += float(info.get("estimated_ram_mb", 0.0) or 0.0)
                if int(info.get("active_ops", 0) or 0) == 0:
                    idle_unloadable.append(comp_name)

        vram_used_gb: Optional[float] = None
        if hw.vram_total_gb is not None and hw.vram_free_gb is not None:
            vram_used_gb = round(max(0.0, hw.vram_total_gb - hw.vram_free_gb), 2)

        with self._lock:
            now = time.monotonic()
            self._expire_stale_reservations_locked(now)
            reserved_mb = round(
                sum(float(v.get("estimated_ram_mb", 0.0) or 0.0) for v in self._active_heavy_ops.values()),
                2,
            )
            if self._active_heavy_ops and reserved_mb > 0.0:
                baseline_ws_min = min(
                    float(v.get("baseline_ws_mb", total_ws_mb))
                    for v in self._active_heavy_ops.values()
                )
                ws_materialized_mb = max(0.0, total_ws_mb - baseline_ws_min)
                unmat_merev_mb = max(0.0, reserved_mb - ws_materialized_mb)

                sys_avail_mb = hw.ram_available_gb * 1024.0
                baseline_sys_max = max(
                    float(v.get("baseline_sys_avail_mb", sys_avail_mb))
                    for v in self._active_heavy_ops.values()
                )
                sys_drop_mb = max(0.0, baseline_sys_max - sys_avail_mb)
                unmat_sys_mb = max(0.0, reserved_mb - sys_drop_mb)
            else:
                unmat_merev_mb = 0.0
                unmat_sys_mb = 0.0

            merev_consumed_gb = (total_ws_mb + unmat_merev_mb) / 1024.0
            remaining_merev_gb = round(max(0.0, self._configured_budget_gb - merev_consumed_gb), 3)
            system_headroom_gb = round(
                max(0.0, (hw.ram_available_gb - self._os_reserve_gb) - (unmat_sys_mb / 1024.0)),
                3,
            )
            admissible_headroom_gb = round(min(remaining_merev_gb, system_headroom_gb), 3)
            effective_budget_gb = round(self._configured_budget_gb, 3)

            snap = ResourceSnapshot(
                timestamp=now,
                system_total_ram_gb=hw.ram_total_gb,
                system_available_ram_gb=hw.ram_available_gb,
                system_ram_usage_pct=hw.ram_usage_pct,
                merev_working_set_mb=total_ws_mb,
                merev_private_committed_mb=total_priv_mb,
                per_process_memory=tuple(proc_records),
                model_allocations_mb=round(model_alloc_mb, 2),
                gpu_detected=hw.gpu_detected,
                gpu_status=hw.gpu_status,
                vram_total_gb=hw.vram_total_gb,
                vram_free_gb=hw.vram_free_gb,
                vram_used_gb=vram_used_gb,
                active_heavy_operations=tuple(self._active_heavy_ops.keys()),
                idle_unloadable_components=tuple(idle_unloadable),
                pending_deferred_count=len(self._deferred_tasks),
                configured_budget_gb=self._configured_budget_gb,
                os_reserve_gb=self._os_reserve_gb,
                effective_budget_gb=effective_budget_gb,
                reserved_allocations_mb=reserved_mb,
                unmaterialized_reserved_mb=round(unmat_merev_mb, 2),
                remaining_merev_allocation_gb=remaining_merev_gb,
                system_headroom_gb=system_headroom_gb,
                admissible_headroom_gb=admissible_headroom_gb,
                attribution_notes=tuple(notes),
            )
            self._update_mode_hysteresis(snap)
            return snap

    def _expire_stale_reservations_locked(self, now: Optional[float] = None) -> int:
        ts = time.monotonic() if now is None else now
        live_thread_ids = {t.ident for t in threading.enumerate() if t.is_alive() and t.ident is not None}
        expired: List[str] = []
        for k, v in self._active_heavy_ops.items():
            exp = v.get("expires_at")
            if exp is None or ts < float(exp):
                continue
            if v.get("pinned"):
                owner_tid = v.get("owner_thread_id")
                if owner_tid is None or owner_tid in live_thread_ids:
                    # Active context-pinned operation on a live thread: auto-renew instead of expiring
                    ttl = float(v.get("ttl_seconds") or self.DEFAULT_RESERVATION_TTL_SECONDS)
                    v["expires_at"] = ts + ttl
                    v["last_heartbeat_at"] = ts
                    v["renew_count"] = int(v.get("renew_count", 0)) + 1
                    continue
            expired.append(k)
        for k in expired:
            self._active_heavy_ops.pop(k, None)
        return len(expired)

    def is_reservation_active(self, reservation_id: Optional[str]) -> bool:
        if not reservation_id:
            return False
        with self._lock:
            self._expire_stale_reservations_locked()
            return reservation_id in self._active_heavy_ops

    def renew_reservation(
        self,
        reservation_id: Optional[str],
        ttl_seconds: Optional[float] = None,
    ) -> bool:
        """Renew/heartbeat an active reservation so long-running work does not expire."""
        if not reservation_id:
            return False
        with self._lock:
            self._expire_stale_reservations_locked()
            entry = self._active_heavy_ops.get(reservation_id)
            if entry is None:
                return False
            now = time.monotonic()
            ttl = float(
                ttl_seconds
                if ttl_seconds is not None
                else (entry.get("ttl_seconds") or self.DEFAULT_RESERVATION_TTL_SECONDS)
            )
            entry["last_heartbeat_at"] = now
            entry["expires_at"] = (now + ttl) if ttl > 0 else None
            entry["renew_count"] = int(entry.get("renew_count", 0)) + 1
            return True

    def has_active_pinned_reservations(self) -> bool:
        with self._lock:
            self._expire_stale_reservations_locked()
            return any(bool(v.get("pinned")) for v in self._active_heavy_ops.values())

    def release_reservation(self, reservation_id: Optional[str]) -> bool:
        """Idempotently release an active memory reservation."""
        if not reservation_id:
            return False
        with self._lock:
            return self._active_heavy_ops.pop(reservation_id, None) is not None

    def clear_reservations(self, force: bool = False) -> int:
        """
        Clear reservations. When force=False, preserves actively pinned reservations
        so concurrent executing operations are never silently invalidated.
        """
        with self._lock:
            if force:
                count = len(self._active_heavy_ops)
                self._active_heavy_ops.clear()
                return count
            unpinned = [k for k, v in self._active_heavy_ops.items() if not v.get("pinned")]
            for k in unpinned:
                self._active_heavy_ops.pop(k, None)
            return len(unpinned)

    def _update_mode_hysteresis(self, snap: ResourceSnapshot) -> BudgetMode:
        """
        Enter restricted/degraded mode immediately under pressure;
        upgrade back toward configured profile only after sustained headroom + 2 clean probes.
        """
        target_base_mode = self._mode_for_budget(self._configured_budget_gb)
        budget_mb = max(256.0, snap.configured_budget_gb * 1024.0)
        utilization = (snap.merev_working_set_mb + snap.reserved_allocations_mb) / budget_mb

        if snap.system_available_ram_gb < self._os_reserve_gb or utilization >= 0.90:
            self._last_downgrade_at = snap.timestamp
            self._clean_recovery_probes = 0
            if snap.system_available_ram_gb < (self._os_reserve_gb - 0.5) or snap.configured_budget_gb <= 2.2:
                self._current_mode = BudgetMode.SURVIVAL
            elif self._current_mode in (BudgetMode.STANDARD_COMPACT, BudgetMode.COMPACT):
                self._current_mode = BudgetMode.RESTRICTED
            return self._current_mode

        # Healthy headroom check for recovery
        if (
            utilization <= 0.75
            and snap.system_available_ram_gb >= (self._os_reserve_gb + 0.5)
            and self._current_mode != target_base_mode
        ):
            self._clean_recovery_probes += 1
            elapsed = snap.timestamp - self._last_downgrade_at
            if self._clean_recovery_probes >= 2 and elapsed >= self._recovery_window_seconds:
                self._current_mode = target_base_mode
                self._clean_recovery_probes = 0
        else:
            self._clean_recovery_probes = 0

        return self._current_mode

    def reclaim_idle(self, target_mb: float = 0.0, force: bool = False) -> List[str]:
        """Reclaim safe idle components registered in ComponentLifecycleRegistry."""
        results = self._registry.reclaim_idle(force=force)
        reclaimed = [name for name, unloaded in results.items() if unloaded]
        if reclaimed:
            logger.info(f"[MemoryBudget] Reclaimed idle components: {reclaimed} (target={target_mb}MB)")
        return reclaimed

    def _parse_priority(self, priority: str | OperationPriority) -> OperationPriority:
        if isinstance(priority, OperationPriority):
            return priority
        return _PRIORITY_NAMES.get(str(priority).lower(), OperationPriority.NORMAL)

    def admit(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
        priority: str | OperationPriority = OperationPriority.NORMAL,
        requires_llm: bool = False,
        requires_gpu: bool = False,
        callback: Optional[Callable[[], Any]] = None,
    ) -> Tuple[bool, str]:
        """
        Compatibility wrapper matching ComponentLifecycleRegistry protocol.
        """
        decision = self.evaluate_admission(
            operation=operation,
            estimated_ram_mb=estimated_ram_mb,
            estimated_vram_mb=estimated_vram_mb,
            priority=priority,
            requires_llm=requires_llm,
            requires_gpu=requires_gpu,
            callback=callback,
        )
        return decision.admitted, decision.reason

    def evaluate_admission(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
        priority: str | OperationPriority = OperationPriority.NORMAL,
        requires_llm: bool = False,
        requires_gpu: bool = False,
        callback: Optional[Callable[[], Any]] = None,
        reserve: bool = False,
        reservation_ttl_seconds: Optional[float] = None,
        pinned: bool = False,
    ) -> AdmissionDecision:
        """
        Pre-flight admission gate for heavy operations.
        Serialized under `self._lock` so concurrent callers cannot race between
        checking headroom and recording a reservation.
        """
        with self._lock:
            return self._evaluate_admission_locked(
                operation=operation,
                estimated_ram_mb=estimated_ram_mb,
                estimated_vram_mb=estimated_vram_mb,
                priority=priority,
                requires_llm=requires_llm,
                requires_gpu=requires_gpu,
                callback=callback,
                reserve=reserve,
                reservation_ttl_seconds=reservation_ttl_seconds,
                pinned=pinned,
            )

    def evaluate_stage_b(self, snap: Optional[ResourceSnapshot] = None) -> StageBGateResult:
        """Evaluate Stage B LLM readiness policy (adaptive GPU-aware or strict_6gb rollback)."""
        current = snap or self.capture_snapshot()
        return self._stage_b_gate_fn(
            ram_available_gb=current.system_available_ram_gb,
            os_reserve_gb=self._os_reserve_gb,
        )

    def _evaluate_admission_locked(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
        priority: str | OperationPriority = OperationPriority.NORMAL,
        requires_llm: bool = False,
        requires_gpu: bool = False,
        callback: Optional[Callable[[], Any]] = None,
        reserve: bool = False,
        reservation_ttl_seconds: Optional[float] = None,
        pinned: bool = False,
    ) -> AdmissionDecision:
        prio = self._parse_priority(priority)
        snap = self.capture_snapshot()
        profile = self.get_profile()

        # 1. Concurrent heavy-operation exclusion
        if len(self._active_heavy_ops) >= profile.max_concurrent_heavy_ops:
            task_id = self._enqueue_deferred(
                operation=operation,
                estimated_ram_mb=estimated_ram_mb,
                estimated_vram_mb=estimated_vram_mb,
                priority=prio,
                reason="deferred_busy_heavy_op",
                callback=callback,
                requires_llm=requires_llm,
                requires_gpu=requires_gpu,
            )
            return AdmissionDecision(
                admitted=False,
                status="deferred_busy_heavy_op",
                reason="deferred_busy_heavy_op: another heavy operation is active",
                mode=profile.mode.value,
                deferred_task_id=task_id,
            )

        # 2. Background learning policy under RESTRICTED / SURVIVAL
        if "learning" in operation.lower() and not profile.allow_background_learning:
            task_id = self._enqueue_deferred(
                operation=operation,
                estimated_ram_mb=estimated_ram_mb,
                estimated_vram_mb=estimated_vram_mb,
                priority=prio,
                reason=f"deferred_profile_{profile.mode.value.lower()}",
                callback=callback,
                requires_llm=requires_llm,
                requires_gpu=requires_gpu,
            )
            return AdmissionDecision(
                admitted=False,
                status="deferred_memory_pressure",
                reason=f"deferred_memory_pressure: background learning paused in {profile.mode.value}",
                mode=profile.mode.value,
                deferred_task_id=task_id,
            )

        # 2b. Dynamic P3 (Background) & P2 (On-demand) prioritization under memory pressure
        if prio == OperationPriority.LOW and (
            snap.system_available_ram_gb < 4.5 or profile.mode in (BudgetMode.RESTRICTED, BudgetMode.SURVIVAL)
        ):
            self.reclaim_idle(target_mb=max(128.0, estimated_ram_mb), force=False)
            task_id = self._enqueue_deferred(
                operation=operation,
                estimated_ram_mb=estimated_ram_mb,
                estimated_vram_mb=estimated_vram_mb,
                priority=prio,
                reason="deferred_priority_p3_pressure",
                callback=callback,
                requires_llm=requires_llm,
                requires_gpu=requires_gpu,
            )
            return AdmissionDecision(
                admitted=False,
                status="deferred_memory_pressure",
                reason=(
                    f"deferred_priority_p3_pressure: P3 background task '{operation}' paused "
                    f"(avail={snap.system_available_ram_gb:.2f}GB, mode={profile.mode.value})"
                ),
                mode=profile.mode.value,
                deferred_task_id=task_id,
            )

        if prio == OperationPriority.NORMAL and (
            snap.system_available_ram_gb < 3.5 or profile.mode == BudgetMode.SURVIVAL
        ):
            self.reclaim_idle(target_mb=max(256.0, estimated_ram_mb), force=False)
            task_id = self._enqueue_deferred(
                operation=operation,
                estimated_ram_mb=estimated_ram_mb,
                estimated_vram_mb=estimated_vram_mb,
                priority=prio,
                reason="deferred_priority_p2_pressure",
                callback=callback,
                requires_llm=requires_llm,
                requires_gpu=requires_gpu,
            )
            return AdmissionDecision(
                admitted=False,
                status="deferred_memory_pressure",
                reason=(
                    f"deferred_priority_p2_pressure: P2 on-demand task '{operation}' deferred "
                    f"(avail={snap.system_available_ram_gb:.2f}GB, mode={profile.mode.value})"
                ),
                mode=profile.mode.value,
                deferred_task_id=task_id,
            )

        # 3. Stage B readiness gate for all local LLM inference
        if requires_llm or "llm" in operation.lower():
            stage_b = self.evaluate_stage_b(snap=snap)
            if not stage_b.ready:
                task_id = self._enqueue_deferred(
                    operation=operation,
                    estimated_ram_mb=estimated_ram_mb,
                    estimated_vram_mb=estimated_vram_mb,
                    priority=prio,
                    reason=stage_b.status,
                    callback=callback,
                    requires_llm=requires_llm,
                    requires_gpu=requires_gpu,
                )
                return AdmissionDecision(
                    admitted=False,
                    status=stage_b.status,
                    reason=stage_b.reason,
                    mode=profile.mode.value,
                    deferred_task_id=task_id,
                )

        # 4. SURVIVAL mode LLM gate (allowed only when verified temporary headroom exists)
        if (requires_llm or "llm" in operation.lower()) and not profile.allow_llm:
            needed_gb = max(0.5, estimated_ram_mb / 1024.0)
            has_temp_headroom = (
                needed_gb <= snap.system_headroom_gb
                and needed_gb <= snap.remaining_merev_allocation_gb
            )
            if not has_temp_headroom:
                task_id = self._enqueue_deferred(
                    operation=operation,
                    estimated_ram_mb=estimated_ram_mb,
                    estimated_vram_mb=estimated_vram_mb,
                    priority=prio,
                    reason="deferred_survival_llm_headroom",
                    callback=callback,
                    requires_llm=requires_llm,
                    requires_gpu=requires_gpu,
                )
                return AdmissionDecision(
                    admitted=False,
                    status="deferred_memory_pressure",
                    reason="deferred_memory_pressure: insufficient temporary headroom for LLM in SURVIVAL mode",
                    mode=profile.mode.value,
                    deferred_task_id=task_id,
                )

        # 4. GPU / VRAM check (separate VRAM budget subtracting active VRAM reservations)
        cpu_fallback = False
        if estimated_vram_mb > 0:
            active_vram_mb = sum(
                float(op.get("estimated_vram_mb", 0.0) or 0.0)
                for op in self._active_heavy_ops.values()
            )
            raw_vram_free_mb = (snap.vram_free_gb * 1024.0) if snap.vram_free_gb is not None else 0.0
            vram_free_mb = max(0.0, raw_vram_free_mb - active_vram_mb)
            if not snap.gpu_detected or snap.gpu_status != "ONLINE" or vram_free_mb < estimated_vram_mb:
                if requires_gpu:
                    return AdmissionDecision(
                        admitted=False,
                        status="rejected_gpu_unavailable",
                        reason="GPU required but unavailable or VRAM insufficient",
                        mode=profile.mode.value,
                    )
                cpu_fallback = True

        # 5. Separate checks for Remaining MEREV Allocation vs. System Headroom
        remaining_merev_mb = snap.remaining_merev_allocation_gb * 1024.0
        system_headroom_mb = snap.system_headroom_gb * 1024.0
        merev_exhausted = estimated_ram_mb > remaining_merev_mb
        sys_headroom_short = estimated_ram_mb > system_headroom_mb

        reclaimed: List[str] = []
        if merev_exhausted or sys_headroom_short:
            reclaimed = self.reclaim_idle(target_mb=estimated_ram_mb, force=False)
            if reclaimed:
                snap = self.capture_snapshot()
                remaining_merev_mb = snap.remaining_merev_allocation_gb * 1024.0
                system_headroom_mb = snap.system_headroom_gb * 1024.0
                merev_exhausted = estimated_ram_mb > remaining_merev_mb
                sys_headroom_short = estimated_ram_mb > system_headroom_mb

        if merev_exhausted or sys_headroom_short:
            if merev_exhausted and sys_headroom_short:
                defer_status = "deferred_budget_and_headroom"
            elif merev_exhausted:
                defer_status = "deferred_merev_budget_exhausted"
            else:
                defer_status = "deferred_insufficient_system_headroom"

            defer_reason = (
                f"{defer_status}: needed={estimated_ram_mb:.1f}MB "
                f"remaining_merev={remaining_merev_mb:.1f}MB "
                f"system_headroom={system_headroom_mb:.1f}MB "
                f"(sys_avail={snap.system_available_ram_gb:.2f}GB, os_reserve={self._os_reserve_gb:.2f}GB)"
            )
            task_id = self._enqueue_deferred(
                operation=operation,
                estimated_ram_mb=estimated_ram_mb,
                estimated_vram_mb=estimated_vram_mb,
                priority=prio,
                reason=defer_status,
                callback=callback,
                requires_llm=requires_llm,
                requires_gpu=requires_gpu,
            )
            return AdmissionDecision(
                admitted=False,
                status=defer_status,
                reason=defer_reason,
                mode=profile.mode.value,
                reclaimed_components=tuple(reclaimed),
                cpu_fallback_recommended=cpu_fallback,
                deferred_task_id=task_id,
            )

        reservation_id: Optional[str] = None
        if reserve:
            now = time.monotonic()
            ttl = (
                self.DEFAULT_RESERVATION_TTL_SECONDS
                if reservation_ttl_seconds is None
                else float(reservation_ttl_seconds)
            )
            reservation_id = f"{operation}:{uuid.uuid4().hex[:6]}"
            self._active_heavy_ops[reservation_id] = {
                "operation": operation,
                "estimated_ram_mb": float(estimated_ram_mb),
                "estimated_vram_mb": float(estimated_vram_mb),
                "started_at": now,
                "last_heartbeat_at": now,
                "ttl_seconds": ttl,
                "expires_at": (now + ttl) if ttl > 0 else None,
                "baseline_ws_mb": float(snap.merev_working_set_mb),
                "baseline_sys_avail_mb": float(snap.system_available_ram_gb * 1024.0),
                "pinned": bool(pinned),
                "owner_thread_id": threading.get_ident(),
                "renew_count": 0,
            }

        return AdmissionDecision(
            admitted=True,
            status="admitted_cpu_fallback" if cpu_fallback else "admitted",
            reason="admitted_cpu_fallback" if cpu_fallback else "admitted",
            mode=profile.mode.value,
            reclaimed_components=tuple(reclaimed),
            cpu_fallback_recommended=cpu_fallback,
            reservation_id=reservation_id,
        )

    def _enqueue_deferred(
        self,
        operation: str,
        estimated_ram_mb: float,
        estimated_vram_mb: float,
        priority: OperationPriority,
        reason: str,
        callback: Optional[Callable[[], Any]],
        requires_llm: bool,
        requires_gpu: bool,
    ) -> str:
        with self._lock:
            task_id = f"def-{uuid.uuid4().hex[:8]}"
            self._deferred_tasks.append(
                DeferredTask(
                    task_id=task_id,
                    operation=operation,
                    estimated_ram_mb=estimated_ram_mb,
                    estimated_vram_mb=estimated_vram_mb,
                    priority=priority,
                    deferred_at=time.monotonic(),
                    reason=reason,
                    callback=callback,
                    requires_llm=requires_llm,
                    requires_gpu=requires_gpu,
                )
            )
            return task_id

    @contextmanager
    def heavy_operation(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
        priority: str | OperationPriority = OperationPriority.NORMAL,
        requires_llm: bool = False,
        requires_gpu: bool = False,
        reservation_ttl_seconds: Optional[float] = None,
    ):
        """Context manager enforcing atomic pre-flight admission, reservation, and guaranteed release."""
        active_outer = self._registry.get_active_thread_reservation()
        if active_outer is not None:
            yield AdmissionDecision(
                admitted=True,
                status="admitted_nested",
                reason=f"admitted_nested:{active_outer.get('operation', '')}",
                mode=self.get_profile().mode.value,
                reservation_id=active_outer.get("reservation_id"),
            )
            return

        decision = self.evaluate_admission(
            operation=operation,
            estimated_ram_mb=estimated_ram_mb,
            estimated_vram_mb=estimated_vram_mb,
            priority=priority,
            requires_llm=requires_llm,
            requires_gpu=requires_gpu,
            reserve=True,
            reservation_ttl_seconds=reservation_ttl_seconds,
            pinned=True,
        )
        if not decision.admitted:
            raise MemoryError(decision.reason)

        self._registry.push_thread_reservation_scope(
            reservation_id=decision.reservation_id,
            operation=operation,
            controller=self,
        )
        try:
            yield decision
        finally:
            self._registry.pop_thread_reservation_scope()
            self.release_reservation(decision.reservation_id)

    def resume_deferred_tasks(self, max_to_resume: int = 1) -> List[Dict[str, Any]]:
        """
        Attempt to resume deferred tasks in priority + anti-starvation order.
        """
        now = time.monotonic()
        with self._lock:
            if not self._deferred_tasks:
                return []

            def sort_key(t: DeferredTask) -> Tuple[int, float]:
                age = now - t.deferred_at
                eff_prio = 0 if age >= self._starvation_age_seconds else int(t.priority)
                return (eff_prio, t.deferred_at)

            self._deferred_tasks.sort(key=sort_key)
            candidates = list(self._deferred_tasks)

        resumed: List[Dict[str, Any]] = []
        for task in candidates:
            if len(resumed) >= max_to_resume:
                break
            decision = self.evaluate_admission(
                operation=task.operation,
                estimated_ram_mb=task.estimated_ram_mb,
                estimated_vram_mb=task.estimated_vram_mb,
                priority=task.priority,
                requires_llm=task.requires_llm,
                requires_gpu=task.requires_gpu,
                callback=None,
            )
            if not decision.admitted:
                task.wait_cycles += 1
                continue

            with self._lock:
                if task in self._deferred_tasks:
                    self._deferred_tasks.remove(task)

            outcome: Dict[str, Any] = {
                "task_id": task.task_id,
                "operation": task.operation,
                "resumed": True,
            }
            if callable(task.callback):
                try:
                    outcome["result"] = task.callback()
                except Exception as exc:
                    outcome["error"] = str(exc)
            resumed.append(outcome)

        return resumed

    def get_status(self) -> Dict[str, Any]:
        snap = self.capture_snapshot()
        profile = self.get_profile()
        return {
            "mode": profile.mode.value,
            "profile": asdict(profile),
            "snapshot": snap.to_dict(),
            "registered_components": self._registry.get_status(),
        }


_GLOBAL_CONTROLLER_LOCK = threading.Lock()
_GLOBAL_CONTROLLER: Optional[MemoryBudgetController] = None


def get_memory_budget_controller() -> MemoryBudgetController:
    global _GLOBAL_CONTROLLER
    with _GLOBAL_CONTROLLER_LOCK:
        if _GLOBAL_CONTROLLER is None:
            _GLOBAL_CONTROLLER = MemoryBudgetController()
        return _GLOBAL_CONTROLLER


def reset_memory_budget_controller(force: bool = False) -> None:
    """
    Reset the global MemoryBudgetController.
    When force=False, refuses to silently invalidate actively executing pinned reservations.
    """
    global _GLOBAL_CONTROLLER
    with _GLOBAL_CONTROLLER_LOCK:
        if _GLOBAL_CONTROLLER is not None:
            if not force and _GLOBAL_CONTROLLER.has_active_pinned_reservations():
                raise RuntimeError(
                    "Cannot reset MemoryBudgetController while active pinned reservations are executing"
                )
            _GLOBAL_CONTROLLER.clear_reservations(force=True)
        _GLOBAL_CONTROLLER = None
        get_lifecycle_registry().set_budget_controller(None)
