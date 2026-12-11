"""
MEREV AI OS — Durable Job Execution Contract and Lifecycle Model.

Defines the canonical, persistent, restart-recoverable job record supporting
extended execution independent of ephemeral HTTP request lifecycles.
"""

from __future__ import annotations

import enum
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


class JobState(str, enum.Enum):
    """Explicit lifecycle states for all MEREV durable execution jobs."""
    QUEUED = "queued"
    INITIALIZING = "initializing"
    RUNNING = "running"
    WAITING = "waiting"
    CHECKPOINTING = "checkpointing"
    RECOVERING = "recovering"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    def is_active(self) -> bool:
        """Return True if job is currently active or capable of running."""
        return self in (
            JobState.QUEUED,
            JobState.INITIALIZING,
            JobState.RUNNING,
            JobState.WAITING,
            JobState.CHECKPOINTING,
            JobState.RECOVERING,
        )

    def is_terminal(self) -> bool:
        """Return True if job has reached a final state."""
        return self in (
            JobState.COMPLETED,
            JobState.FAILED,
            JobState.CANCELLED,
        )


class FailureClassification(str, enum.Enum):
    """Standardized failure categories for bounded retry and error reporting."""
    TIMEOUT = "timeout"
    RESOURCE_EXHAUSTED = "resource_exhausted"
    UNHANDLED_TOOL = "unhandled_tool"
    PERMISSION_DENIED = "permission_denied"
    INTERRUPTED_BY_RESTART = "interrupted_by_restart"
    INTERRUPTED_BY_SHUTDOWN = "interrupted_by_shutdown"
    CANCELLED_BY_USER = "cancelled_by_user"
    EXECUTION_ERROR = "execution_error"
    CIRCUIT_BREAKER_OPEN = "circuit_breaker_open"
    MODEL_UNAVAILABLE = "model_unavailable"


@dataclass
class JobProgressUpdate:
    """Incremental progress event recorded during execution."""
    timestamp: float
    stage: str
    progress: float  # 0.0 to 1.0
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "stage": self.stage,
            "progress": round(self.progress, 3),
            "message": self.message,
        }


@dataclass
class JobCheckpoint:
    """Durable state snapshot captured at a meaningful execution boundary."""
    checkpoint_id: str
    step_index: int
    step_name: str
    timestamp: float
    completed_steps: List[str] = field(default_factory=list)
    pending_steps: List[str] = field(default_factory=list)
    step_outputs: Dict[str, Any] = field(default_factory=dict)
    state_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DurableJob:
    """
    Durable, persistent job record for extended MEREV execution.
    Can be serialized, checkpointed, and resumed across application restarts.
    """
    job_id: str
    query: str
    correlation_id: str
    job_type: str = "extended"  # "interactive", "extended", "self_diagnostic", "evolution", "document"
    status: JobState = JobState.QUEUED
    session_id: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    updated_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    time_budget_s: float = 600.0  # 10 minutes default budget
    progress: float = 0.0
    current_stage: str = "queued"
    progress_updates: List[JobProgressUpdate] = field(default_factory=list)
    checkpoints: List[JobCheckpoint] = field(default_factory=list)
    retry_count: int = 0
    max_retries: int = 2
    failure_classification: Optional[FailureClassification] = None
    error_message: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    artifacts: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Telemetry
    model_used: Optional[str] = None
    inference_duration_s: float = 0.0
    prompt_eval_duration_s: float = 0.0
    tool_duration_s: float = 0.0
    tools_used: List[str] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        query: str,
        correlation_id: Optional[str] = None,
        job_type: str = "extended",
        session_id: Optional[str] = None,
        time_budget_s: float = 600.0,
        metadata: Optional[Dict[str, Any]] = None,
        max_retries: int = 2,
    ) -> DurableJob:
        """Factory constructor for a new durable job."""
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        corr_id = correlation_id or f"corr-{uuid.uuid4().hex[:12]}"
        now = time.time()
        job = cls(
            job_id=job_id,
            query=query,
            correlation_id=corr_id,
            job_type=job_type,
            status=JobState.QUEUED,
            session_id=session_id,
            created_at=now,
            updated_at=now,
            time_budget_s=time_budget_s,
            metadata=dict(metadata or {}),
            max_retries=max_retries,
        )
        job.add_progress("queued", 0.0, "Job created and queued for execution")
        return job

    def add_progress(self, stage: str, progress: float, message: str) -> None:
        """Record an incremental progress update."""
        now = time.time()
        self.current_stage = stage
        self.progress = max(0.0, min(1.0, progress))
        self.updated_at = now
        update = JobProgressUpdate(
            timestamp=now,
            stage=stage,
            progress=self.progress,
            message=message,
        )
        self.progress_updates.append(update)

    def create_checkpoint(
        self,
        step_index: int,
        step_name: str,
        completed_steps: List[str],
        pending_steps: List[str],
        step_outputs: Optional[Dict[str, Any]] = None,
        state_summary: str = "",
    ) -> JobCheckpoint:
        """Capture and append an execution checkpoint."""
        now = time.time()
        ckpt = JobCheckpoint(
            checkpoint_id=f"ckpt-{uuid.uuid4().hex[:8]}",
            step_index=step_index,
            step_name=step_name,
            timestamp=now,
            completed_steps=list(completed_steps),
            pending_steps=list(pending_steps),
            step_outputs=dict(step_outputs or {}),
            state_summary=state_summary,
        )
        self.checkpoints.append(ckpt)
        self.status = JobState.CHECKPOINTING
        self.updated_at = now
        self.add_progress(
            f"checkpoint_{step_index}",
            self.progress,
            f"Checkpoint saved at step {step_index}: {step_name}",
        )
        return ckpt

    def get_latest_checkpoint(self) -> Optional[JobCheckpoint]:
        """Return the most recent checkpoint if any exists."""
        return self.checkpoints[-1] if self.checkpoints else None

    def mark_completed(self, result: Dict[str, Any], artifacts: Optional[List[Dict[str, Any]]] = None) -> None:
        """Transition job to COMPLETED state."""
        now = time.time()
        self.status = JobState.COMPLETED
        self.completed_at = now
        self.updated_at = now
        self.progress = 1.0
        self.result = result
        if artifacts:
            self.artifacts.extend(artifacts)
        self.add_progress("completed", 1.0, "Job completed successfully")

    def mark_failed(
        self,
        error_message: str,
        classification: FailureClassification = FailureClassification.EXECUTION_ERROR,
    ) -> None:
        """Transition job to FAILED state."""
        now = time.time()
        self.status = JobState.FAILED
        self.completed_at = now
        self.updated_at = now
        self.error_message = error_message
        self.failure_classification = classification
        self.add_progress("failed", self.progress, f"Job failed: {error_message}")

    def mark_cancelled(self, reason: str = "Cancelled by user") -> None:
        """Transition job to CANCELLED state."""
        now = time.time()
        self.status = JobState.CANCELLED
        self.completed_at = now
        self.updated_at = now
        self.error_message = reason
        self.failure_classification = FailureClassification.CANCELLED_BY_USER
        self.add_progress("cancelled", self.progress, f"Job cancelled: {reason}")

    def mark_interrupted_by_shutdown(self, reason: str = "Interrupted by application shutdown") -> None:
        """Record application shutdown interruption truthfully without losing checkpoints."""
        now = time.time()
        self.status = JobState.FAILED
        self.completed_at = now
        self.updated_at = now
        self.error_message = reason
        self.failure_classification = FailureClassification.INTERRUPTED_BY_SHUTDOWN
        self.add_progress("interrupted_by_shutdown", self.progress, f"Job interrupted by shutdown: {reason}")

    def mark_interrupted_by_restart(self, reason: str = "Interrupted by application restart") -> None:
        """Record application restart interruption truthfully without losing checkpoints."""
        now = time.time()
        self.status = JobState.FAILED
        self.completed_at = now
        self.updated_at = now
        self.error_message = reason
        self.failure_classification = FailureClassification.INTERRUPTED_BY_RESTART
        self.add_progress("interrupted_by_restart", self.progress, f"Job interrupted by restart: {reason}")

    def to_dict(self) -> Dict[str, Any]:
        """Serialize job for API and persistent JSON storage."""
        return {
            "job_id": self.job_id,
            "query": self.query,
            "correlation_id": self.correlation_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "session_id": self.session_id,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "time_budget_s": self.time_budget_s,
            "progress": round(self.progress, 3),
            "current_stage": self.current_stage,
            "progress_updates": [u.to_dict() for u in self.progress_updates[-30:]],  # bounded to last 30
            "checkpoints_count": len(self.checkpoints),
            "checkpoints": [c.to_dict() for c in self.checkpoints[-10:]],  # bounded
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "failure_classification": self.failure_classification.value if self.failure_classification else None,
            "error_message": self.error_message,
            "result": self.result,
            "artifacts": self.artifacts,
            "metadata": self.metadata,
            "telemetry": {
                "model_used": self.model_used,
                "inference_duration_s": round(self.inference_duration_s, 2),
                "prompt_eval_duration_s": round(self.prompt_eval_duration_s, 2),
                "tool_duration_s": round(self.tool_duration_s, 2),
                "tools_used": self.tools_used,
                "total_elapsed_s": round((self.completed_at or time.time()) - (self.started_at or self.created_at), 2),
            },
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DurableJob:
        """Deserialize job from dictionary."""
        updates = [
            JobProgressUpdate(
                timestamp=u.get("timestamp", 0.0),
                stage=u.get("stage", ""),
                progress=u.get("progress", 0.0),
                message=u.get("message", ""),
            )
            for u in data.get("progress_updates", [])
        ]
        checkpoints = [
            JobCheckpoint(
                checkpoint_id=c.get("checkpoint_id", ""),
                step_index=c.get("step_index", 0),
                step_name=c.get("step_name", ""),
                timestamp=c.get("timestamp", 0.0),
                completed_steps=c.get("completed_steps", []),
                pending_steps=c.get("pending_steps", []),
                step_outputs=c.get("step_outputs", {}),
                state_summary=c.get("state_summary", ""),
            )
            for c in data.get("checkpoints", [])
        ]
        status_val = data.get("status", "queued")
        try:
            status = JobState(status_val)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Unknown durable job status: {status_val!r}") from exc

        fail_cls = data.get("failure_classification")
        classification = None
        if fail_cls:
            try:
                classification = FailureClassification(fail_cls)
            except ValueError:
                classification = FailureClassification.EXECUTION_ERROR

        telemetry = data.get("telemetry", {})

        return cls(
            job_id=data["job_id"],
            query=data.get("query", ""),
            correlation_id=data.get("correlation_id", ""),
            job_type=data.get("job_type", "extended"),
            status=status,
            session_id=data.get("session_id"),
            created_at=data.get("created_at", time.time()),
            started_at=data.get("started_at"),
            updated_at=data.get("updated_at", time.time()),
            completed_at=data.get("completed_at"),
            time_budget_s=data.get("time_budget_s", 600.0),
            progress=data.get("progress", 0.0),
            current_stage=data.get("current_stage", "queued"),
            progress_updates=updates,
            checkpoints=checkpoints,
            retry_count=data.get("retry_count", 0),
            max_retries=data.get("max_retries", 2),
            failure_classification=classification,
            error_message=data.get("error_message"),
            result=data.get("result"),
            artifacts=data.get("artifacts", []),
            metadata=data.get("metadata", {}),
            model_used=telemetry.get("model_used"),
            inference_duration_s=telemetry.get("inference_duration_s", 0.0),
            prompt_eval_duration_s=telemetry.get("prompt_eval_duration_s", 0.0),
            tool_duration_s=telemetry.get("tool_duration_s", 0.0),
            tools_used=telemetry.get("tools_used", []),
        )
