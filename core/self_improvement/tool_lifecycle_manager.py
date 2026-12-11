"""
Governed Tool Lifecycle Manager & Dynamic Registration Gateway.

Enforces the canonical tool capability activation lifecycle:
GENERATED → VERIFIED → APPROVED → PROMOTED → REGISTERED → CANARY → ACTIVE
With automatic failure monitoring, quarantine, and rollback:
(ACTIVE / CANARY → QUARANTINED / ROLLED_BACK / INACTIVE)

Integrates directly with ToolRegistry, ToolFactory, and ToolIndex without creating
parallel registries or bypassing governance boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json
import os
import time
from typing import Any, Mapping

from tools.tool_registry import BUILTIN_TOOLS, ToolRegistry


class ToolLifecycleState(str, Enum):
    GENERATED = "generated"
    VERIFIED = "verified"
    APPROVED = "approved"
    PROMOTED = "promoted"
    REGISTERED = "registered"
    CANARY = "canary"
    ACTIVE = "active"
    QUARANTINED = "quarantined"
    ROLLED_BACK = "rolled_back"
    INACTIVE = "inactive"


# Permitted lifecycle state transitions
VALID_TRANSITIONS: dict[ToolLifecycleState, set[ToolLifecycleState]] = {
    ToolLifecycleState.GENERATED: {ToolLifecycleState.VERIFIED, ToolLifecycleState.INACTIVE},
    ToolLifecycleState.VERIFIED: {ToolLifecycleState.APPROVED, ToolLifecycleState.INACTIVE},
    ToolLifecycleState.APPROVED: {ToolLifecycleState.PROMOTED, ToolLifecycleState.INACTIVE},
    ToolLifecycleState.PROMOTED: {ToolLifecycleState.REGISTERED, ToolLifecycleState.ROLLED_BACK, ToolLifecycleState.INACTIVE},
    ToolLifecycleState.REGISTERED: {ToolLifecycleState.CANARY, ToolLifecycleState.ROLLED_BACK, ToolLifecycleState.INACTIVE},
    ToolLifecycleState.CANARY: {ToolLifecycleState.ACTIVE, ToolLifecycleState.QUARANTINED, ToolLifecycleState.ROLLED_BACK},
    ToolLifecycleState.ACTIVE: {ToolLifecycleState.QUARANTINED, ToolLifecycleState.ROLLED_BACK, ToolLifecycleState.INACTIVE},
    ToolLifecycleState.QUARANTINED: {ToolLifecycleState.ROLLED_BACK, ToolLifecycleState.ACTIVE, ToolLifecycleState.INACTIVE},
    ToolLifecycleState.ROLLED_BACK: {ToolLifecycleState.INACTIVE, ToolLifecycleState.ACTIVE},
    ToolLifecycleState.INACTIVE: set(),
}


@dataclass(frozen=True)
class ToolLifecycleRecord:
    tool_name: str
    state: ToolLifecycleState
    version: int
    target_file: str
    created_at: str
    updated_at: str
    consecutive_failures: int
    total_executions: int
    total_failures: int
    previous_version: int | None = None
    backup_file: str | None = None
    canary_status: str | None = None
    provenance: Mapping[str, Any] = field(default_factory=dict)
    history: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "state": self.state.value,
            "version": self.version,
            "target_file": self.target_file,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "consecutive_failures": self.consecutive_failures,
            "total_executions": self.total_executions,
            "total_failures": self.total_failures,
            "previous_version": self.previous_version,
            "backup_file": self.backup_file,
            "canary_status": self.canary_status,
            "provenance": dict(self.provenance),
            "history": list(self.history),
        }


class ToolLifecycleManager:
    """
    Manages controlled activation, dynamic registration, health monitoring,
    and automatic rollback for generated tools.
    """

    DEFAULT_STORE_PATH = "data/tool_lifecycle.json"
    CONSECUTIVE_FAILURE_THRESHOLD = 3
    FAILURE_RATE_THRESHOLD = 0.5
    MIN_SAMPLE_SIZE_FOR_RATE = 4

    def __init__(
        self,
        store_path: str = DEFAULT_STORE_PATH,
        registry: ToolRegistry | None = None,
    ) -> None:
        self._store_path = store_path
        self._registry = registry
        os.makedirs(os.path.dirname(os.path.abspath(store_path)), exist_ok=True)
        self._records: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, dict[str, Any]]:
        if os.path.exists(self._store_path):
            try:
                with open(self._store_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        validated = {}
                        for k, v in data.items():
                            if isinstance(v, dict) and "state" in v and "tool_name" in v:
                                try:
                                    ToolLifecycleState(v["state"])
                                    validated[k] = v
                                except ValueError:
                                    print(f"[ToolLifecycleManager] Corrupted state '{v.get('state')}' for '{k}' — defaulting to INACTIVE")
                                    v["state"] = ToolLifecycleState.INACTIVE.value
                                    validated[k] = v
                        return validated
            except Exception as exc:
                print(f"[ToolLifecycleManager] Failed loading store: {exc} — failing safe")
        return {}
    def _save(self) -> None:
        try:
            with open(self._store_path, "w", encoding="utf-8") as f:
                json.dump(self._records, f, indent=2)
        except Exception as e:
            print(f"[ToolLifecycleManager] Save failed: {e}")

    def get_state(self, tool_name: str) -> ToolLifecycleState | None:
        rec = self._records.get(tool_name.lower().strip())
        if rec:
            return ToolLifecycleState(rec["state"])
        return None

    def get_record(self, tool_name: str) -> ToolLifecycleRecord | None:
        rec = self._records.get(tool_name.lower().strip())
        if not rec:
            return None
        return ToolLifecycleRecord(
            tool_name=rec["tool_name"],
            state=ToolLifecycleState(rec["state"]),
            version=rec.get("version", 1),
            target_file=rec.get("target_file", ""),
            created_at=rec.get("created_at", ""),
            updated_at=rec.get("updated_at", ""),
            consecutive_failures=rec.get("consecutive_failures", 0),
            total_executions=rec.get("total_executions", 0),
            total_failures=rec.get("total_failures", 0),
            previous_version=rec.get("previous_version"),
            backup_file=rec.get("backup_file"),
            canary_status=rec.get("canary_status"),
            provenance=rec.get("provenance", {}),
            history=tuple(rec.get("history", ())),
        )

    def transition(
        self,
        tool_name: str,
        to_state: ToolLifecycleState,
        reason: str = "",
        target_file: str = "",
        provenance: dict[str, Any] | None = None,
    ) -> ToolLifecycleRecord:
        """Advance a tool through the lifecycle with transition integrity enforcement."""
        name = tool_name.lower().strip()
        now = time.strftime("%Y-%m-%dT%H:%M:%S")

        rec = self._records.get(name)
        if not rec:
            # Initial state registration
            if to_state not in (
                ToolLifecycleState.GENERATED,
                ToolLifecycleState.VERIFIED,
                ToolLifecycleState.APPROVED,
                ToolLifecycleState.PROMOTED,
                ToolLifecycleState.REGISTERED,
            ):
                raise ValueError(f"Initial lifecycle state must be GENERATED, VERIFIED, APPROVED, PROMOTED or REGISTERED, got {to_state}")
            rec = {
                "tool_name": name,
                "state": to_state.value,
                "version": 1,
                "target_file": target_file,
                "created_at": now,
                "updated_at": now,
                "consecutive_failures": 0,
                "total_executions": 0,
                "total_failures": 0,
                "provenance": provenance or {},
                "history": [{"from": None, "to": to_state.value, "timestamp": now, "reason": reason}],
            }
            self._records[name] = rec
            self._save()
            return self.get_record(name)  # type: ignore

        current_state = ToolLifecycleState(rec["state"])
        valid_next = VALID_TRANSITIONS.get(current_state, set())

        if to_state not in valid_next:
            raise ValueError(
                f"Invalid lifecycle transition for '{name}': {current_state.value} -> {to_state.value}. "
                f"Allowed transitions: {[s.value for s in valid_next]}"
            )

        rec["state"] = to_state.value
        rec["updated_at"] = now
        if target_file:
            rec["target_file"] = target_file
        if provenance:
            rec.setdefault("provenance", {}).update(provenance)

        rec.setdefault("history", []).append({
            "from": current_state.value,
            "to": to_state.value,
            "timestamp": now,
            "reason": reason,
        })

        self._records[name] = rec
        self._save()
        return self.get_record(name)  # type: ignore

    def register_and_activate(
        self,
        tool_name: str,
        target_file: str,
        description: str = "",
        provenance: dict[str, Any] | None = None,
        registry: ToolRegistry | None = None,
    ) -> tuple[bool, str]:
        """
        Execute atomic registration, canary probing, and activation in ToolRegistry.

        Full sequence:
        PROMOTED -> REGISTERED -> CANARY -> ACTIVE
        """
        reg = registry or self._registry
        if not reg:
            raise ValueError("ToolRegistry instance is required for dynamic activation")

        clean_name = tool_name.lower().strip()

        # 1. Prohibit overwriting permanent built-in capabilities
        if clean_name in BUILTIN_TOOLS:
            return False, f"Refusing to overwrite permanent built-in tool: '{clean_name}'"

        # 2. Reject unpromoted tools (governance enforcement)
        rec = self._records.get(clean_name)
        if not rec:
            return False, f"Refusing to register unpromoted tool '{clean_name}': no lifecycle record found"

        current_state = ToolLifecycleState(rec["state"])

        # 3. Reject duplicate registration of already active tool
        if current_state == ToolLifecycleState.ACTIVE:
            return False, f"Duplicate registration rejected: tool '{clean_name}' is already active"

        if current_state != ToolLifecycleState.PROMOTED:
            return False, f"Refusing to register tool '{clean_name}' in state '{current_state.value}': expected 'promoted'"

        # 4. Advance to REGISTERED
        self.transition(
            clean_name,
            ToolLifecycleState.REGISTERED,
            reason="Promoted artifact submitted for dynamic registration",
            target_file=target_file,
            provenance=provenance,
        )

        # 5. Invalidate factory cache and attempt module loading
        reg.factory._invalidate_cache(clean_name)
        module = reg.factory.load_tool(clean_name)
        if not module:
            reg.index.unregister(clean_name)
            self.transition(clean_name, ToolLifecycleState.ROLLED_BACK, reason="Module load failure on registration")
            return False, f"Failed to load module for promoted tool '{clean_name}'"

        if not hasattr(module, "run") or not callable(module.run):
            reg.index.unregister(clean_name)
            self.transition(clean_name, ToolLifecycleState.ROLLED_BACK, reason="Module does not expose callable run()")
            return False, f"Tool module '{clean_name}' does not expose callable 'run(input_data: str)'"

        # 6. Advance to CANARY
        self.transition(clean_name, ToolLifecycleState.CANARY, reason="Module loaded; entering canary execution gate")
        self._records[clean_name]["canary_status"] = "canary_testing"
        self._save()

        # 7. Canary execution probe via isolated execution boundary
        canary_input = "canary_health_check"
        try:
            canary_res = reg.execute(clean_name, canary_input)
            if canary_res.get("status") != "success":
                err_msg = str(canary_res.get("data", "Canary returned error"))
                self._records[clean_name]["canary_status"] = "canary_failed"
                self._save()
                reg.factory._invalidate_cache(clean_name)
                reg.index.unregister(clean_name)
                self.transition(clean_name, ToolLifecycleState.QUARANTINED, reason=f"Canary probe failed: {err_msg}")
                return False, f"Canary probe failed: {err_msg}"
        except Exception as exc:
            self._records[clean_name]["canary_status"] = "canary_failed"
            self._save()
            reg.factory._invalidate_cache(clean_name)
            reg.index.unregister(clean_name)
            self.transition(clean_name, ToolLifecycleState.QUARANTINED, reason=f"Canary probe raised uncaught exception: {exc}")
            return False, f"Canary probe failed with exception: {exc}"

        # 8. Canary passed! Register into canonical ToolIndex and advance to ACTIVE
        self._records[clean_name]["canary_status"] = "canary_passed"
        self._save()
        reg.index.register(clean_name, description or f"Autonomous tool: {clean_name}")
        self.transition(clean_name, ToolLifecycleState.ACTIVE, reason="Canary probe passed; capability activated")

        return True, f"Tool '{clean_name}' successfully activated in ToolRegistry"

    def record_execution(
        self,
        tool_name: str,
        success: bool,
        latency_seconds: float = 0.0,
        error_message: str = "",
        registry: ToolRegistry | None = None,
    ) -> ToolLifecycleState:
        """
        Record runtime telemetry and trigger automatic rollback if safety thresholds are breached.
        """
        clean_name = tool_name.lower().strip()
        rec = self._records.get(clean_name)
        if not rec:
            return ToolLifecycleState.INACTIVE

        rec["total_executions"] = rec.get("total_executions", 0) + 1
        rec["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")

        reg = registry or self._registry

        if success:
            rec["consecutive_failures"] = 0
            if reg:
                try:
                    reg.index.record_success(clean_name)
                except Exception:
                    pass
        else:
            rec["consecutive_failures"] = rec.get("consecutive_failures", 0) + 1
            rec["total_failures"] = rec.get("total_failures", 0) + 1
            if reg:
                try:
                    reg.index.record_failure(clean_name)
                except Exception:
                    pass

        self._save()

        # Health & Failure Threshold Check
        current_state = ToolLifecycleState(rec["state"])
        if current_state == ToolLifecycleState.ACTIVE:
            consecutive = rec["consecutive_failures"]
            total = rec["total_executions"]
            failures = rec["total_failures"]

            # Breach check
            breached = False
            breach_reason = ""

            if consecutive >= self.CONSECUTIVE_FAILURE_THRESHOLD:
                breached = True
                breach_reason = f"Consecutive failures ({consecutive}) exceeded threshold ({self.CONSECUTIVE_FAILURE_THRESHOLD})"
            elif total >= self.MIN_SAMPLE_SIZE_FOR_RATE and (failures / total) >= self.FAILURE_RATE_THRESHOLD:
                breached = True
                breach_reason = f"Failure rate ({failures}/{total} = {failures/total:.1%}) exceeded threshold ({self.FAILURE_RATE_THRESHOLD:.1%})"

            if breached:
                print(f"[ToolLifecycleManager] {breach_reason} on tool '{clean_name}' — executing rollback")
                if reg:
                    reg.factory._invalidate_cache(clean_name)
                    # Restore from backup or remove broken file
                    reg.rollback_tool(clean_name)

                # Record rollback in lifecycle history
                self.transition(clean_name, ToolLifecycleState.ROLLED_BACK, reason=breach_reason)

                prev_version = rec.get("previous_version")
                if prev_version and reg and reg.factory.tool_exists(clean_name):
                    rec["version"] = prev_version
                    rec["consecutive_failures"] = 0
                    self.transition(
                        clean_name,
                        ToolLifecycleState.ACTIVE,
                        reason=f"Restored to previous known-good v{prev_version} after rollback ({breach_reason})",
                    )
                    return ToolLifecycleState.ACTIVE

                return ToolLifecycleState.ROLLED_BACK

        return ToolLifecycleState(rec["state"])
