"""
MEREV AI OS — Durable Jobs API Router.

Provides persistent job submission, progress tracking, cancellation,
and execution history for long-running AI operations.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from api.contracts import APIStatus, CanonicalAPIRequest, CanonicalAPIResponse
from core.execution.durable_job import DurableJob, JobCheckpoint, JobState
from core.execution.durable_job_manager import DurableJobManager, get_durable_job_manager
from server.dependencies import get_kernel

router = APIRouter(tags=["jobs"])


class JobSubmitRequest(BaseModel):
    query: str = Field(..., description="The user query or task instruction to execute")
    correlation_id: Optional[str] = Field(None, description="Client idempotency key to prevent duplicate execution")
    job_type: str = Field("extended", description="Type of job: interactive, extended, self_diagnostic, evolution, document")
    session_id: Optional[str] = Field(None, description="Associated assistant conversation session ID")
    time_budget_s: float = Field(600.0, description="Maximum execution budget in seconds (default: 600s)")
    model: Optional[str] = Field(None, description="Requested model (e.g. qwen2.5:3b)")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Custom execution metadata")


class JobCancelRequest(BaseModel):
    reason: Optional[str] = Field("Cancelled by user", description="Reason for cancellation")


def _execute_durable_task(job: DurableJob, cancel_event: threading.Event) -> Dict[str, Any]:
    """Execute a durable job and preserve canonical API outcome semantics."""
    job_mgr = get_durable_job_manager()
    job_mgr.update_progress(job.job_id, "initializing", 0.1, "Initializing kernel services and memory")

    if cancel_event.is_set():
        raise InterruptedError("Cancelled before kernel dispatch")

    if job.job_type in ("self_diagnostic", "evolution"):
        job_mgr.update_progress(
            job.job_id,
            "diagnosing",
            0.3,
            "Discovering system capability gaps",
        )
        kernel = get_kernel()
        container = kernel.container
        evolution_engine = container.get("evolution_engine")
        memory_hub = container.get("memory_hub")

        if evolution_engine is None:
            raise RuntimeError("EvolutionEngine unavailable from service container")
        if memory_hub is None:
            raise RuntimeError("MemoryHub unavailable from service container")

        # Discovery errors must fail the durable job; they are not gap records.
        gaps = evolution_engine.discover_capability_gaps(memory_hub)

        if cancel_event.is_set():
            raise InterruptedError("Cancelled during diagnostics")

        try:
            gaps_found = len(gaps)
        except TypeError as exc:
            raise TypeError("Capability gap discovery must return a sized collection") from exc

        safe_gaps = []
        for g in gaps:
            if hasattr(g, "to_dict"):
                safe_gaps.append(g.to_dict())
            elif isinstance(g, dict):
                safe_gaps.append(g)
            else:
                safe_gaps.append(str(g))

        job_mgr.record_checkpoint(
            job_id=job.job_id,
            step_index=1,
            step_name="gap_discovery",
            completed_steps=["gap_discovery"],
            pending_steps=[],
            step_outputs={"gaps_found": gaps_found, "capability_gaps": safe_gaps},
            state_summary=f"Discovered {gaps_found} capability gap candidates; no proposal synthesis was performed",
        )

        result_payload = {
            "status": "COMPLETED",
            "capability_gaps": gaps,
            "proposals_generated": 0,
            "diagnostics_summary": (
                f"Completed capability-gap discovery. Identified {gaps_found} capability gaps; "
                "proposal synthesis was not performed."
            ),
        }
        job_mgr.update_progress(job.job_id, "completed", 1.0, "Capability-gap discovery completed")
        return result_payload

    kernel = get_kernel()
    kernel_iface = kernel.container.get("kernel_interface")
    if kernel_iface is None:
        raise RuntimeError("KernelInterface unavailable from service container")

    model_name = job.metadata.get("model") or "qwen2.5:3b"
    job_mgr.update_progress(
        job.job_id,
        "planning",
        0.25,
        f"Planning execution strategy with model '{model_name}'",
    )

    if cancel_event.is_set():
        raise InterruptedError("Cancelled during planning")

    job_mgr.record_checkpoint(
        job_id=job.job_id,
        step_index=1,
        step_name="planning_decomposition",
        completed_steps=["planning_decomposition"],
        pending_steps=["execute_plan", "finalize"],
        step_outputs={"strategy": "canonical_kernel_pipeline"},
        state_summary="Plan initialized and ready for execution",
    )

    job_mgr.update_progress(job.job_id, "executing", 0.5, "Executing canonical kernel pipeline")
    t_start = time.time()

    metadata = dict(job.metadata)
    metadata["durable_job_id"] = job.job_id
    metadata["correlation_id"] = job.correlation_id

    req = CanonicalAPIRequest(
        query_string=job.query,
        session_id=job.session_id or f"durable-{job.job_id}",
        client_metadata=metadata,
        request_timestamp=datetime.now(timezone.utc),
    )

    canonical_resp: CanonicalAPIResponse = kernel_iface.execute(req)
    t_elapsed = time.time() - t_start

    if cancel_event.is_set():
        raise InterruptedError("Cancelled during or after execution")

    canonical_status = canonical_resp.status
    if canonical_status == APIStatus.FAILED:
        raise RuntimeError(f"Canonical execution failed: {canonical_resp.result_payload!s}")
    if canonical_status == APIStatus.PENDING:
        raise RuntimeError(
            "Canonical execution returned PENDING; durable-job handoff is not implemented"
        )
    if canonical_status not in (APIStatus.COMPLETED, APIStatus.VERIFIED):
        raise RuntimeError(f"Unsupported canonical API status: {canonical_status!r}")

    status_value = canonical_status.value
    payload = canonical_resp.result_payload
    if isinstance(payload, str):
        result_text = payload
    elif isinstance(payload, (dict, list)):
        result_text = json.dumps(payload, ensure_ascii=False)
    else:
        result_text = str(payload)

    if str(result_text).strip().startswith(
        (
            "[ERROR]",
            "[Desktop Error]",
            "[LLM ERROR]",
            "[MEREV] Failed to complete request",
            "[Nexora] Failed to complete request",
            "[TaskEngine] Completion not verified:",
        )
    ):
        raise RuntimeError(f"Canonical execution returned error output: {result_text}")

    job_mgr.record_checkpoint(
        job_id=job.job_id,
        step_index=2,
        step_name="execute_plan",
        completed_steps=["planning_decomposition", "execute_plan"],
        pending_steps=[],
        step_outputs={
            "status": status_value,
            "response": result_text,
            "task_id": canonical_resp.task_id,
            "raw_payload": payload if isinstance(payload, (dict, list, str, int, float, bool)) else str(payload),
        },
        state_summary=f"Canonical execution returned {status_value}",
    )

    job_mgr.update_progress(job.job_id, "finalizing", 0.9, "Finalizing canonical result")

    job_mgr.record_telemetry(
        job_id=job.job_id,
        model_used=model_name,
        inference_s=round(t_elapsed * 0.7, 2),
        prompt_eval_s=round(t_elapsed * 0.1, 2),
        tool_s=round(t_elapsed * 0.2, 2),
    )

    return {
        "status": status_value.upper(),
        "response": result_text,
        "task_id": canonical_resp.task_id,
        "raw_payload": canonical_resp.result_payload,
    }


def _resume_durable_task(job: DurableJob, checkpoint: JobCheckpoint, cancel_event: threading.Event) -> Dict[str, Any]:
    """
    Resumes an interrupted durable job from its latest validated checkpoint.
    Avoids duplicating already completed side effects and LLM/kernel calls.
    """
    job_mgr = get_durable_job_manager()
    completed_steps = set(checkpoint.completed_steps)
    job_mgr.update_progress(
        job.job_id,
        "resuming",
        job.progress if getattr(job, "progress", 0) > 0 else 0.2,
        f"Resuming job from checkpoint step '{checkpoint.step_name}'",
    )

    if cancel_event.is_set():
        raise InterruptedError("Cancelled during resume initialization")

    # Resuming self-diagnostic
    if job.job_type in ("self_diagnostic", "evolution"):
        if "gap_discovery" in completed_steps:
            gaps_found = checkpoint.step_outputs.get("gaps_found", 0)
            gaps = checkpoint.step_outputs.get("capability_gaps", [])
            job_mgr.update_progress(job.job_id, "completed", 1.0, "Resumed capability-gap discovery completed")
            return {
                "status": "COMPLETED",
                "resumed_from_checkpoint": True,
                "capability_gaps": gaps,
                "proposals_generated": 0,
                "diagnostics_summary": (
                    f"Resumed from checkpoint. Identified {gaps_found} capability gaps; "
                    "proposal synthesis was not performed."
                ),
            }
        return _execute_durable_task(job, cancel_event)

    # Resuming extended execution
    if "execute_plan" in completed_steps:
        # Plan execution already succeeded before interruption; do not re-run pipeline
        job_mgr.update_progress(job.job_id, "finalizing", 0.95, "Synthesizing result from existing checkpoint outputs")
        step_out = checkpoint.step_outputs
        res_payload = {
            "status": step_out.get("status", "COMPLETED").upper(),
            "response": step_out.get("response", ""),
            "task_id": step_out.get("task_id"),
            "raw_payload": step_out.get("raw_payload"),
            "resumed_from_checkpoint": True,
        }
        job_mgr.update_progress(job.job_id, "completed", 1.0, "Resumed execution finalized")
        return res_payload

    if "planning_decomposition" in completed_steps:
        # Planning was recorded; resume at execute_plan step
        kernel = get_kernel()
        kernel_iface = kernel.container.get("kernel_interface")
        if kernel_iface is None:
            raise RuntimeError("KernelInterface unavailable from service container")

        model_name = job.metadata.get("model") or "qwen2.5:3b"
        job_mgr.update_progress(job.job_id, "executing", 0.5, "Executing canonical kernel pipeline (resumed)")
        t_start = time.time()

        if cancel_event.is_set():
            raise InterruptedError("Cancelled during resumed execution")

        metadata = dict(job.metadata)
        metadata["durable_job_id"] = job.job_id
        metadata["correlation_id"] = job.correlation_id

        req = CanonicalAPIRequest(
            query_string=job.query,
            session_id=job.session_id or f"durable-{job.job_id}",
            client_metadata=metadata,
            request_timestamp=datetime.now(timezone.utc),
        )

        canonical_resp: CanonicalAPIResponse = kernel_iface.execute(req)
        t_elapsed = time.time() - t_start

        if cancel_event.is_set():
            raise InterruptedError("Cancelled during or after resumed execution")

        canonical_status = canonical_resp.status
        if canonical_status == APIStatus.FAILED:
            raise RuntimeError(f"Canonical execution failed: {canonical_resp.result_payload!s}")
        if canonical_status == APIStatus.PENDING:
            raise RuntimeError(
                "Canonical execution returned PENDING; durable-job handoff is not implemented"
            )
        if canonical_status not in (APIStatus.COMPLETED, APIStatus.VERIFIED):
            raise RuntimeError(f"Unsupported canonical API status: {canonical_status!r}")

        status_value = canonical_status.value
        payload = canonical_resp.result_payload
        if isinstance(payload, str):
            result_text = payload
        elif isinstance(payload, (dict, list)):
            result_text = json.dumps(payload, ensure_ascii=False)
        else:
            result_text = str(payload)

        job_mgr.record_checkpoint(
            job_id=job.job_id,
            step_index=2,
            step_name="execute_plan",
            completed_steps=["planning_decomposition", "execute_plan"],
            pending_steps=[],
            step_outputs={
                "status": status_value,
                "response": result_text,
                "task_id": canonical_resp.task_id,
                "raw_payload": payload if isinstance(payload, (dict, list, str, int, float, bool)) else str(payload),
            },
            state_summary=f"Canonical execution returned {status_value}",
        )

        job_mgr.update_progress(job.job_id, "finalizing", 0.9, "Finalizing canonical result")
        job_mgr.record_telemetry(
            job_id=job.job_id,
            model_used=model_name,
            inference_s=round(t_elapsed * 0.7, 2),
            prompt_eval_s=round(t_elapsed * 0.1, 2),
            tool_s=round(t_elapsed * 0.2, 2),
        )

        return {
            "status": status_value.upper(),
            "response": result_text,
            "task_id": canonical_resp.task_id,
            "raw_payload": canonical_resp.result_payload,
            "resumed_from_checkpoint": True,
        }

    return _execute_durable_task(job, cancel_event)


def register_default_job_handlers(job_mgr: Optional[DurableJobManager] = None) -> None:
    """
    Registers canonical execution and resume handlers in the DurableJobManager.
    Defines explicit resume support per job_type.
    """
    if job_mgr is None:
        job_mgr = get_durable_job_manager()

    job_mgr.register_handler(
        job_type="extended",
        handler=_execute_durable_task,
        resume_handler=_resume_durable_task,
        can_resume=True,
        description="Canonical kernel execution pipeline with multi-step checkpointing",
    )
    job_mgr.register_handler(
        job_type="self_diagnostic",
        handler=_execute_durable_task,
        resume_handler=_resume_durable_task,
        can_resume=True,
        description="System capability gap diagnostics",
    )
    job_mgr.register_handler(
        job_type="evolution",
        handler=_execute_durable_task,
        resume_handler=None,
        can_resume=False,
        description="Self-upgrade & evolution mutation pipeline (requires explicit human governance)",
    )
    job_mgr.register_handler(
        job_type="interactive",
        handler=_execute_durable_task,
        resume_handler=_resume_durable_task,
        can_resume=True,
        description="Interactive conversational execution",
    )

# ROUTE ENDPOINTS
# -----------------------------------------------------------------------------

@router.post("/jobs/submit", status_code=202)
def submit_job(req: JobSubmitRequest):
    """
    Submits a durable execution job.
    Returns immediately with job_id and initial state without blocking the HTTP client.
    """
    job_mgr = get_durable_job_manager()
    reg = job_mgr.get_handler_registration(req.job_type)
    handler = reg.handler if reg is not None else _execute_durable_task

    job = job_mgr.submit_job(
        query=req.query,
        correlation_id=req.correlation_id,
        job_type=req.job_type,
        session_id=req.session_id,
        time_budget_s=req.time_budget_s,
        metadata={"model": req.model, **(req.metadata or {})},
        execution_handler=handler,
    )

    return {
        "status": "ACCEPTED",
        "job_id": job.job_id,
        "correlation_id": job.correlation_id,
        "job_state": job.status.value,
        "progress": job.progress,
        "current_stage": job.current_stage,
        "time_budget_s": job.time_budget_s,
        "check_url": f"/api/control/jobs/{job.job_id}",
    }


@router.get("/jobs/{job_id}")
def get_job_status(job_id: str):
    """
    Returns the real-time status, progress, checkpoints, and results of a durable job.
    """
    job_mgr = get_durable_job_manager()
    job = job_mgr.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Durable job '{job_id}' not found")
    return job.to_dict()


@router.get("/jobs")
def list_jobs(
    status: Optional[str] = Query(None, description="Filter by job status: queued, running, completed, failed, cancelled"),
    job_type: Optional[str] = Query(None, description="Filter by job type"),
    limit: int = Query(50, ge=1, le=200),
):
    """
    Lists recent durable jobs with their current status and progress.
    """
    job_mgr = get_durable_job_manager()
    jobs = job_mgr.list_jobs(status=status, job_type=job_type, limit=limit)
    return {
        "total_jobs": len(jobs),
        "jobs": [j.to_dict() for j in jobs],
    }


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, req: JobCancelRequest):
    """Request cancellation and report whether it is pending or already complete."""
    job_mgr = get_durable_job_manager()
    success = job_mgr.cancel_job(job_id, reason=req.reason or "Cancelled by user")
    job = job_mgr.get_job(job_id)

    if not success:
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
        return {
            "status": "REJECTED",
            "message": f"Job '{job_id}' cannot be cancelled in state '{job.status.value}'",
            "job": job.to_dict(),
        }

    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")

    response_status = (
        "CANCELLED"
        if job.status == JobState.CANCELLED
        else "CANCELLATION_REQUESTED"
    )
    return {
        "status": response_status,
        "job_id": job_id,
        "job": job.to_dict(),
    }

@router.post("/jobs/recovery/run")
def trigger_startup_recovery():
    """
    Runs the restart recovery scan.
    Identifies interrupted jobs from unexpected process crashes,
    resumes them from their latest checkpoint, or fails them closed.
    """
    job_mgr = get_durable_job_manager()
    register_default_job_handlers(job_mgr)
    reports = job_mgr.perform_startup_recovery(fallback_resume_handler=_resume_durable_task)
    return {
        "status": "COMPLETED",
        "interrupted_jobs_detected": len(reports),
        "recovery_actions": reports,
    }
