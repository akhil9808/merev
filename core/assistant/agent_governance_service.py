"""
MEREV AI Operating System — Agent Governance & Multi-Step Execution Service.

Phase 4.7 Deliverable:
Manages governed agent execution, step-by-step progress tracking, human-in-the-loop
approval gates for privileged operations, execution history, and artifact logging.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional


_DEFAULT_GOVERNANCE_STORE = Path("data/agent_governance_records.json")


@dataclass
class WorkflowStep:
    step_id: int
    title: str
    tool: Optional[str] = None
    status: str = "pending"  # "pending" | "running" | "completed" | "failed" | "skipped"
    result: Optional[str] = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


@dataclass
class ApprovalRequest:
    approval_id: str
    workflow_id: str
    action_type: str  # "file_write" | "file_delete" | "system_modify" | "network_request"
    target: str
    parameters: dict[str, Any] = field(default_factory=dict)
    risk_level: str = "medium"  # "low" | "medium" | "high"
    status: str = "pending"     # "pending" | "approved" | "rejected"
    requested_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    resolved_at: Optional[str] = None
    reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentWorkflowRecord:
    workflow_id: str
    goal: str
    agent_name: str
    status: str = "running"  # "running" | "completed" | "waiting_approval" | "failed" | "cancelled"
    steps: list[WorkflowStep] = field(default_factory=list)
    pending_approval: Optional[ApprovalRequest] = None
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["steps"] = [asdict(s) if isinstance(s, WorkflowStep) else s for s in self.steps]
        if self.pending_approval and isinstance(self.pending_approval, ApprovalRequest):
            data["pending_approval"] = self.pending_approval.to_dict()
        return data


class AgentGovernanceService:
    """
    Central governance and tracking engine for multi-step autonomous agent operations.
    """

    def __init__(self, store_path: Path | str = _DEFAULT_GOVERNANCE_STORE):
        self.store_path = Path(store_path)
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self._records: dict[str, AgentWorkflowRecord] = {}
        self._load()

    def _load(self) -> None:
        if not self.store_path.exists():
            return
        try:
            with open(self.store_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
                for wid, rdata in raw.items():
                    steps = [
                        WorkflowStep(**s) for s in rdata.get("steps", [])
                    ]
                    approval = None
                    if rdata.get("pending_approval"):
                        approval = ApprovalRequest(**rdata["pending_approval"])

                    self._records[wid] = AgentWorkflowRecord(
                        workflow_id=wid,
                        goal=rdata.get("goal", ""),
                        agent_name=rdata.get("agent_name", "merev_agent"),
                        status=rdata.get("status", "completed"),
                        steps=steps,
                        pending_approval=approval,
                        artifacts=rdata.get("artifacts", []),
                        created_at=rdata.get("created_at", ""),
                        completed_at=rdata.get("completed_at"),
                        error=rdata.get("error"),
                    )
        except Exception as exc:
            print(f"[AgentGovernanceService] Warning loading records: {exc}")
            self._records = {}

    def _save(self) -> None:
        try:
            with open(self.store_path, "w", encoding="utf-8") as f:
                json.dump({wid: r.to_dict() for wid, r in self._records.items()}, f, indent=2)
        except Exception as exc:
            print(f"[AgentGovernanceService] Error saving records: {exc}")

    def create_workflow(self, goal: str, agent_name: str = "merev_local_agent", planned_steps: Optional[list[str]] = None) -> AgentWorkflowRecord:
        wid = f"wf-{uuid.uuid4().hex[:8]}"
        steps = []
        if planned_steps:
            for idx, step_desc in enumerate(planned_steps):
                steps.append(WorkflowStep(
                    step_id=idx + 1,
                    title=step_desc,
                    status="pending",
                ))
        else:
            steps.append(WorkflowStep(step_id=1, title=goal, status="running"))

        record = AgentWorkflowRecord(
            workflow_id=wid,
            goal=goal,
            agent_name=agent_name,
            status="running",
            steps=steps,
        )
        self._records[wid] = record
        self._save()
        return record

    def update_step(
        self,
        workflow_id: str,
        step_id: int,
        status: str,
        result: Optional[str] = None,
        error: Optional[str] = None,
        tool: Optional[str] = None,
    ) -> Optional[AgentWorkflowRecord]:
        record = self._records.get(workflow_id)
        if not record:
            return None

        for s in record.steps:
            if s.step_id == step_id:
                s.status = status
                if result:
                    s.result = result
                if error:
                    s.error = error
                if tool:
                    s.tool = tool
                if status == "running" and not s.started_at:
                    s.started_at = datetime.now(timezone.utc).isoformat()
                elif status in ("completed", "failed"):
                    s.finished_at = datetime.now(timezone.utc).isoformat()
                break

        # Check if all completed
        if all(s.status == "completed" for s in record.steps):
            record.status = "completed"
            record.completed_at = datetime.now(timezone.utc).isoformat()
        elif any(s.status == "failed" for s in record.steps):
            record.status = "failed"
            record.error = error or "Step execution failed"

        self._save()
        return record

    def request_approval(
        self,
        workflow_id: str,
        action_type: str,
        target: str,
        parameters: Optional[dict[str, Any]] = None,
        risk_level: str = "medium",
    ) -> ApprovalRequest:
        record = self._records.get(workflow_id)
        app_id = f"appr-{uuid.uuid4().hex[:8]}"
        approval = ApprovalRequest(
            approval_id=app_id,
            workflow_id=workflow_id,
            action_type=action_type,
            target=target,
            parameters=parameters or {},
            risk_level=risk_level,
            status="pending",
        )
        if record:
            record.pending_approval = approval
            record.status = "waiting_approval"
        self._save()
        return approval

    def resolve_approval(self, approval_id: str, approved: bool, reason: str = "") -> Optional[ApprovalRequest]:
        for record in self._records.values():
            if record.pending_approval and record.pending_approval.approval_id == approval_id:
                appr = record.pending_approval
                appr.status = "approved" if approved else "rejected"
                appr.resolved_at = datetime.now(timezone.utc).isoformat()
                appr.reason = reason
                if approved:
                    record.status = "running"
                else:
                    record.status = "cancelled"
                    record.error = f"Action rejected: {reason or 'User denied authorization'}"
                self._save()
                return appr
        return None

    def add_artifact(self, workflow_id: str, name: str, path: str, artifact_type: str = "document") -> None:
        record = self._records.get(workflow_id)
        if record:
            record.artifacts.append({
                "name": name,
                "path": path,
                "type": artifact_type,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            self._save()

    def get_workflow(self, workflow_id: str) -> Optional[AgentWorkflowRecord]:
        return self._records.get(workflow_id)

    def list_executions(self, limit: int = 15) -> list[dict[str, Any]]:
        sorted_records = sorted(self._records.values(), key=lambda r: r.created_at, reverse=True)
        return [r.to_dict() for r in sorted_records[:limit]]

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        pending = []
        for r in self._records.values():
            if r.pending_approval and r.pending_approval.status == "pending":
                pending.append(r.pending_approval.to_dict())
        return pending

    def cancel_workflow(self, workflow_id: str) -> bool:
        record = self._records.get(workflow_id)
        if record and record.status in ("running", "waiting_approval"):
            record.status = "cancelled"
            record.completed_at = datetime.now(timezone.utc).isoformat()
            self._save()
            return True
        return False


_global_governance_service: Optional[AgentGovernanceService] = None


def get_agent_governance_service() -> AgentGovernanceService:
    global _global_governance_service
    if _global_governance_service is None:
        _global_governance_service = AgentGovernanceService()
    return _global_governance_service
