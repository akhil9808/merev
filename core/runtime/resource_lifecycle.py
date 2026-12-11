"""
MEREV Phase 3 — Component Lifecycle Registry & Memory Budget Integration Interface.

This module is NOT an independent memory/resource controller.
It provides a lightweight registration and lifecycle-coordination seam so heavy
subsystems (OCR, Browser, Whisper STT, MCP Bridge, Embeddings, Ingestion) can:
  1. Register their estimated memory footprint, loaded state, and active-op count.
  2. Expose safe idle-unload and explicit shutdown callbacks.
  3. Query an optional central Memory Budget Controller (via `set_budget_controller`)
     for pre-flight admission checks without duplicating controller logic.
"""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

logger = logging.getLogger("merev.lifecycle")


class MemoryBudgetControllerProtocol(Protocol):
    """Contract expected from the central Memory Budget Controller."""

    def admit(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
    ) -> Tuple[bool, str]:
        ...


@dataclass(frozen=True)
class AdmissionLease:
    """Result of a reservation-aware admission acquisition."""

    admitted: bool
    reason: str
    status: str = "admitted"
    reservation_id: Optional[str] = None
    is_nested: bool = False
    operation: str = ""


@dataclass
class ComponentLifecycleHook:
    """Lifecycle descriptor registered by a heavy MEREV subsystem."""

    name: str
    estimated_ram_mb: float
    is_loaded_fn: Callable[[], bool]
    active_ops_fn: Callable[[], int]
    unload_fn: Callable[[bool], bool]
    shutdown_fn: Callable[[], None]
    status_fn: Optional[Callable[[], Dict[str, Any]]] = None


class ComponentLifecycleRegistry:
    """Thread-safe registry of heavy MEREV components and their lifecycle hooks."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._hooks: Dict[str, ComponentLifecycleHook] = {}
        self._budget_controller: Optional[Any] = None
        self._thread_state = threading.local()

    def _get_thread_stack(self) -> List[Dict[str, Any]]:
        stack = getattr(self._thread_state, "reservation_stack", None)
        if stack is None:
            stack = []
            self._thread_state.reservation_stack = stack
        return stack

    def get_active_thread_reservation(self) -> Optional[Dict[str, Any]]:
        stack = self._get_thread_stack()
        return stack[-1] if stack else None

    def push_thread_reservation_scope(
        self,
        reservation_id: Optional[str],
        operation: str,
        controller: Optional[Any] = None,
    ) -> None:
        self._get_thread_stack().append(
            {
                "reservation_id": reservation_id,
                "operation": operation,
                "controller": controller,
            }
        )

    def pop_thread_reservation_scope(self) -> Optional[Dict[str, Any]]:
        stack = self._get_thread_stack()
        return stack.pop() if stack else None

    def register(self, hook: ComponentLifecycleHook) -> None:
        with self._lock:
            self._hooks[hook.name] = hook

    def unregister(self, name: str) -> None:
        with self._lock:
            self._hooks.pop(name, None)

    def set_budget_controller(self, controller: Optional[Any]) -> None:
        """Attach or detach the central Memory Budget Controller."""
        with self._lock:
            self._budget_controller = controller

    def get_budget_controller(self) -> Optional[Any]:
        with self._lock:
            return self._budget_controller

    def check_admission(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
    ) -> Tuple[bool, str]:
        """
        Pre-flight admission check for heavy operations.

        Delegates to the registered central Memory Budget Controller when present;
        reuses an active thread-local outer reservation if already nested.
        """
        active_outer = self.get_active_thread_reservation()
        if active_outer is not None:
            return True, f"admitted_nested:{active_outer.get('operation', '')}"

        with self._lock:
            controller = self._budget_controller

        if controller is None:
            return True, "admitted_no_budget_controller"

        admit_fn = getattr(controller, "admit", None)
        if callable(admit_fn):
            try:
                res = admit_fn(
                    operation=operation,
                    estimated_ram_mb=estimated_ram_mb,
                    estimated_vram_mb=estimated_vram_mb,
                )
                if isinstance(res, tuple) and len(res) >= 2:
                    return bool(res[0]), str(res[1])
                return bool(res), "admitted" if res else "deferred_memory_pressure"
            except Exception as exc:
                logger.warning(f"[LifecycleRegistry] Budget admission check failed for '{operation}': {exc}")
                return True, f"admitted_controller_error:{exc}"

        return True, "admitted_default"

    def acquire_reservation(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
        priority: str = "normal",
        requires_llm: bool = False,
        requires_gpu: bool = False,
        reservation_ttl_seconds: Optional[float] = None,
        pinned: bool = False,
    ) -> AdmissionLease:
        """
        Acquire a persistent reservation for an operation, or reuse the active
        outer reservation when called nested on the same thread.
        """
        active_outer = self.get_active_thread_reservation()
        if active_outer is not None:
            return AdmissionLease(
                admitted=True,
                reason=f"admitted_nested:{active_outer.get('operation', '')}",
                status="admitted_nested",
                reservation_id=active_outer.get("reservation_id"),
                is_nested=True,
                operation=operation,
            )

        with self._lock:
            controller = self._budget_controller

        if controller is None:
            return AdmissionLease(
                admitted=True,
                reason="admitted_no_budget_controller",
                status="admitted_no_budget_controller",
                operation=operation,
            )

        eval_fn = getattr(controller, "evaluate_admission", None)
        if callable(eval_fn):
            try:
                dec = eval_fn(
                    operation=operation,
                    estimated_ram_mb=estimated_ram_mb,
                    estimated_vram_mb=estimated_vram_mb,
                    priority=priority,
                    requires_llm=requires_llm,
                    requires_gpu=requires_gpu,
                    reserve=True,
                    reservation_ttl_seconds=reservation_ttl_seconds,
                    pinned=pinned,
                )
                return AdmissionLease(
                    admitted=bool(dec.admitted),
                    reason=str(dec.reason),
                    status=str(dec.status),
                    reservation_id=getattr(dec, "reservation_id", None),
                    is_nested=False,
                    operation=operation,
                )
            except Exception as exc:
                logger.warning(f"[LifecycleRegistry] Reservation acquisition failed for '{operation}': {exc}")
                return AdmissionLease(
                    admitted=True,
                    reason=f"admitted_controller_error:{exc}",
                    status="admitted_controller_error",
                    operation=operation,
                )

        admitted, reason = self.check_admission(
            operation=operation,
            estimated_ram_mb=estimated_ram_mb,
            estimated_vram_mb=estimated_vram_mb,
        )
        return AdmissionLease(
            admitted=admitted,
            reason=reason,
            status="admitted" if admitted else "deferred_memory_pressure",
            operation=operation,
        )

    def is_lease_active(self, lease: Optional[AdmissionLease]) -> bool:
        """Return True if the lease's underlying reservation is still active on the controller."""
        if lease is None or not lease.admitted:
            return False
        if not lease.reservation_id:
            return True
        with self._lock:
            controller = self._budget_controller
        if controller is None:
            return False
        fn = getattr(controller, "is_reservation_active", None)
        return bool(fn(lease.reservation_id)) if callable(fn) else True

    def renew_lease(
        self,
        lease: Optional[AdmissionLease],
        ttl_seconds: Optional[float] = None,
    ) -> bool:
        """Renew an active lease's reservation TTL."""
        if lease is None or not lease.admitted or not lease.reservation_id:
            return False
        with self._lock:
            controller = self._budget_controller
        if controller is None:
            return False
        fn = getattr(controller, "renew_reservation", None)
        return bool(fn(lease.reservation_id, ttl_seconds=ttl_seconds)) if callable(fn) else False

    def ensure_lease_active(self, lease: Optional[AdmissionLease]) -> None:
        """Raise RuntimeError if an operation's reservation lease is no longer active."""
        if not self.is_lease_active(lease):
            raise RuntimeError("Reservation lease is no longer active or was invalidated")

    def release_reservation(self, lease: Optional[AdmissionLease]) -> bool:
        """Release a reservation held by an outermost AdmissionLease."""
        if lease is None or lease.is_nested or not lease.reservation_id:
            return False

        with self._lock:
            controller = self._budget_controller

        if controller is None:
            return False

        rel_fn = getattr(controller, "release_reservation", None)
        if callable(rel_fn):
            try:
                return bool(rel_fn(lease.reservation_id))
            except Exception as exc:
                logger.warning(f"[LifecycleRegistry] Reservation release failed for '{lease.reservation_id}': {exc}")
                return False
        return False

    @contextmanager
    def admitted_operation(
        self,
        operation: str,
        estimated_ram_mb: float = 0.0,
        estimated_vram_mb: float = 0.0,
        priority: str = "normal",
        requires_llm: bool = False,
        requires_gpu: bool = False,
        reservation_ttl_seconds: Optional[float] = None,
    ):
        """
        Backward-compatible context manager that acquires a persistent reservation,
        prevents duplicate reservations on nested calls, and guarantees release in finally.
        """
        lease = self.acquire_reservation(
            operation=operation,
            estimated_ram_mb=estimated_ram_mb,
            estimated_vram_mb=estimated_vram_mb,
            priority=priority,
            requires_llm=requires_llm,
            requires_gpu=requires_gpu,
            reservation_ttl_seconds=reservation_ttl_seconds,
            pinned=True,
        )
        if not lease.admitted:
            yield lease
            return

        if not lease.is_nested:
            self.push_thread_reservation_scope(
                reservation_id=lease.reservation_id,
                operation=operation,
                controller=self.get_budget_controller(),
            )
        try:
            yield lease
        finally:
            if not lease.is_nested:
                self.pop_thread_reservation_scope()
                self.release_reservation(lease)

    def get_status(self) -> Dict[str, Dict[str, Any]]:
        """Return non-blocking lifecycle snapshot of all registered components."""
        with self._lock:
            hooks = list(self._hooks.values())

        snapshot: Dict[str, Dict[str, Any]] = {}
        for h in hooks:
            try:
                loaded = bool(h.is_loaded_fn())
                active = int(h.active_ops_fn())
                extra = h.status_fn() if callable(h.status_fn) else {}
                snapshot[h.name] = {
                    "loaded": loaded,
                    "active_ops": active,
                    "estimated_ram_mb": h.estimated_ram_mb if loaded else 0.0,
                    "configured_ram_mb": h.estimated_ram_mb,
                    **(extra if isinstance(extra, dict) else {}),
                }
            except Exception as exc:
                snapshot[h.name] = {"error": str(exc)}
        return snapshot

    def reclaim_idle(self, force: bool = False) -> Dict[str, bool]:
        """Ask all registered components to unload if idle (or force-unload)."""
        with self._lock:
            hooks = list(self._hooks.values())

        results: Dict[str, bool] = {}
        for h in hooks:
            try:
                if not h.is_loaded_fn():
                    results[h.name] = False
                    continue
                if not force and h.active_ops_fn() > 0:
                    results[h.name] = False
                    continue
                results[h.name] = bool(h.unload_fn(force))
            except Exception as exc:
                logger.warning(f"[LifecycleRegistry] Reclaim failed for '{h.name}': {exc}")
                results[h.name] = False
        return results

    def shutdown_all(self) -> List[str]:
        """Run explicit shutdown hooks for all registered components."""
        with self._lock:
            hooks = list(self._hooks.values())

        closed: List[str] = []
        for h in hooks:
            try:
                h.shutdown_fn()
                closed.append(h.name)
            except Exception as exc:
                logger.warning(f"[LifecycleRegistry] Shutdown error for '{h.name}': {exc}")
        return closed


_GLOBAL_LIFECYCLE_REGISTRY = ComponentLifecycleRegistry()


def get_lifecycle_registry() -> ComponentLifecycleRegistry:
    """Return the process-wide component lifecycle registry."""
    return _GLOBAL_LIFECYCLE_REGISTRY
