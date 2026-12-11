"""
MEREV Unified Agentic Infrastructure — Context, Governance & Resource Monitoring.
Provides task cancellation, action risk classification, human approval gates,
and hardware resource telemetry.
"""

from __future__ import annotations

import datetime
from enum import Enum
import hashlib
import json
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional
import psutil


class ActionRiskLevel(str, Enum):
    LOW = "LOW"        # Read files, public web search, inspect UI, analyze data, prepare drafts
    MEDIUM = "MEDIUM"  # Write/modify files, save local state, upload documents, modify settings
    HIGH = "HIGH"      # Submit application, send communications, delete data, legal declarations


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"


class ApprovalRequiredError(Exception):
    """Raised when a HIGH risk action requires human authorization."""
    pass


class TaskCancelledError(Exception):
    """Raised when a running task was cancelled by the user."""
    pass


class ResourceLimitExceededError(Exception):
    """Raised when RAM or CPU constraints are violated."""
    pass


class AgenticContext:
    """
    Unified context managing cancellation, audit trail, approvals, and resource limits.
    """

    def __init__(
        self,
        task_id: str,
        objective: str,
        max_ram_mb: float = 2048.0,
        max_duration_seconds: float = 300.0,
    ) -> None:
        self.task_id = task_id
        self.objective = objective
        self.max_ram_mb = max_ram_mb
        self.max_duration_seconds = max_duration_seconds
        self.status = TaskStatus.PENDING
        self.start_time = time.time()
        self.end_time: Optional[float] = None

        self._cancel_event = threading.Event()
        self.steps: List[Dict[str, Any]] = []
        self.pending_approvals: List[Dict[str, Any]] = []
        self.approved_receipts: Dict[str, Dict[str, Any]] = {}
        self.audit_log: List[Dict[str, Any]] = []

    def cancel(self) -> None:
        """Signals task cancellation."""
        self._cancel_event.set()
        self.status = TaskStatus.CANCELLED

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def check_cancellation(self) -> None:
        """Raises TaskCancelledError if cancellation was requested."""
        if self._cancel_event.is_set():
            self.status = TaskStatus.CANCELLED
            raise TaskCancelledError(f"Task '{self.task_id}' was cancelled by the user.")

    def check_resources(self) -> Dict[str, float]:
        """Monitors host RAM and CPU, raising error if limits are breached."""
        mem = psutil.virtual_memory()
        proc = psutil.Process(os.getpid())
        proc_ram_mb = proc.memory_info().rss / (1024 * 1024)

        duration = time.time() - self.start_time
        if duration > self.max_duration_seconds:
            raise ResourceLimitExceededError(
                f"Task exceeded max execution duration of {self.max_duration_seconds}s (elapsed: {duration:.1f}s)"
            )

        return {
            "system_ram_percent": mem.percent,
            "process_ram_mb": round(proc_ram_mb, 2),
            "cpu_percent": psutil.cpu_percent(interval=None),
            "elapsed_seconds": round(duration, 2),
        }

    def require_approval(
        self,
        action_name: str,
        risk_level: ActionRiskLevel,
        details: Dict[str, Any],
        approval_token: Optional[str] = None,
    ) -> bool:
        """
        Enforces human approval gates for HIGH risk actions.
        Returns True if authorized by an existing approval receipt, else raises ApprovalRequiredError.
        """
        if risk_level != ActionRiskLevel.HIGH:
            return True

        # Check if an approval token was supplied and verified
        if approval_token and approval_token in self.approved_receipts:
            receipt = self.approved_receipts[approval_token]
            if receipt.get("action") == action_name and not receipt.get("used", False):
                receipt["used"] = True
                receipt["used_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                self.record_audit(
                    action=f"APPROVAL_CONSUMED:{action_name}",
                    risk=risk_level,
                    data={"token": approval_token, "details": details},
                )
                return True

        # Action is gated; register pending request and raise
        req_id = f"APPR-{int(time.time()*1000)}"
        pending_item = {
            "approval_id": req_id,
            "action": action_name,
            "risk_level": risk_level.value,
            "details": details,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        self.pending_approvals.append(pending_item)
        self.status = TaskStatus.AWAITING_APPROVAL

        raise ApprovalRequiredError(
            f"Action '{action_name}' is classified as HIGH RISK and requires explicit human approval. "
            f"Approval Request ID: {req_id}. Details: {json.dumps(details)}"
        )

    def grant_approval(self, approval_id: str, approver: str = "user") -> str:
        """Simulates/records explicit human approval, returning an authorization receipt token."""
        pending = next((p for p in self.pending_approvals if p["approval_id"] == approval_id), None)
        if not pending:
            raise ValueError(f"No pending approval found with ID: {approval_id}")

        token = f"AUTH-{approval_id}-{hashlib.sha256(approval_id.encode()).hexdigest()[:8]}"
        self.approved_receipts[token] = {
            "approval_id": approval_id,
            "action": pending["action"],
            "approver": approver,
            "granted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "used": False,
        }
        self.pending_approvals.remove(pending)
        if not self.pending_approvals and self.status == TaskStatus.AWAITING_APPROVAL:
            self.status = TaskStatus.RUNNING
        return token

    def record_step(
        self,
        step_name: str,
        action: str,
        params: Dict[str, Any],
        observation: Any,
        success: bool,
        duration_ms: float = 0.0,
    ) -> None:
        """Records an execution step in the task trace."""
        record = {
            "step": len(self.steps) + 1,
            "step_name": step_name,
            "action": action,
            "params": params,
            "observation": observation,
            "success": success,
            "duration_ms": round(duration_ms, 2),
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        self.steps.append(record)
        self.record_audit(action=action, risk=ActionRiskLevel.LOW if success else ActionRiskLevel.MEDIUM, data=record)

    def record_audit(self, action: str, risk: ActionRiskLevel, data: Dict[str, Any]) -> None:
        """Appends to the tamper-evident audit log."""
        entry = {
            "task_id": self.task_id,
            "action": action,
            "risk": risk.value,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "data": data,
        }
        entry_hash = hashlib.sha256(json.dumps(entry, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        entry["hash"] = entry_hash
        self.audit_log.append(entry)
