"""
MEREV AI OS — Durable Job Manager & Execution Engine.

Provides persistent job tracking, asynchronous background execution,
checkpointing, request deduplication, typed handler registry,
graceful shutdown lifecycle, and automatic restart recovery.
"""

from __future__ import annotations

import concurrent.futures
from dataclasses import dataclass
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.execution.durable_job import (
    DurableJob,
    FailureClassification,
    JobCheckpoint,
    JobState,
)

logger = logging.getLogger("merev.durable_jobs")

DEFAULT_JOBS_STORAGE_PATH = Path(
    os.environ.get("MEREV_DURABLE_JOBS_PATH", "data/durable_jobs.json")
)


@dataclass
class JobHandlerRegistration:
    """Typed registration for a durable job execution and resume handler."""
    job_type: str
    handler: Callable[[DurableJob, threading.Event], Dict[str, Any]]
    resume_handler: Optional[Callable[[DurableJob, JobCheckpoint, threading.Event], Dict[str, Any]]] = None
    can_resume: bool = False
    description: str = ""


class DurableJobManager:
    """
    Singleton-capable manager for durable jobs.
    Persists state to disk, runs long-running tasks in background worker threads,
    enforces graceful shutdown boundaries, and handles crash/restart recovery.
    """

    _instance: Optional[DurableJobManager] = None
    _instance_lock = threading.Lock()

    def __init__(self, storage_path: Optional[Path] = None, max_workers: int = 4) -> None:
        self.storage_path = storage_path or DEFAULT_JOBS_STORAGE_PATH
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._jobs: Dict[str, DurableJob] = {}
        self._cancellation_events: Dict[str, threading.Event] = {}
        self._cancellation_reasons: Dict[str, str] = {}
        self._handler_registry: Dict[str, JobHandlerRegistration] = {}
        self._active_futures: Dict[str, concurrent.futures.Future] = {}
        self._is_shutting_down: bool = False
        self._is_shutdown: bool = False
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="merev-durable-worker",
        )
        self._load_from_disk()

    @classmethod
    def get_instance(cls, storage_path: Optional[Path] = None) -> DurableJobManager:
        """Return the process-level singleton instance."""
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(storage_path)
            return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset the singleton instance (used for test isolation)."""
        with cls._instance_lock:
            if cls._instance is not None:
                try:
                    cls._instance.shutdown(timeout=2.0)
                except Exception:
                    pass
                cls._instance = None

    # -------------------------------------------------------------------------
    # HANDLER REGISTRATION
    # -------------------------------------------------------------------------

    def register_handler(
        self,
        job_type: str,
        handler: Callable[[DurableJob, threading.Event], Dict[str, Any]],
        resume_handler: Optional[Callable[[DurableJob, JobCheckpoint, threading.Event], Dict[str, Any]]] = None,
        can_resume: bool = False,
        description: str = "",
    ) -> None:
        """Register a typed execution and optional resume handler for a job type."""
        with self._lock:
            self._handler_registry[job_type] = JobHandlerRegistration(
                job_type=job_type,
                handler=handler,
                resume_handler=resume_handler,
                can_resume=can_resume,
                description=description,
            )

    def get_handler_registration(self, job_type: str) -> Optional[JobHandlerRegistration]:
        """Return the handler registration for a job type if registered."""
        with self._lock:
            return self._handler_registry.get(job_type)

    def is_resumable(self, job_type: str) -> bool:
        """Return True if the job type has a registered, resumable handler."""
        with self._lock:
            reg = self._handler_registry.get(job_type)
            return bool(reg and reg.can_resume and reg.resume_handler is not None)

    # -------------------------------------------------------------------------
    # PERSISTENCE
    # -------------------------------------------------------------------------

    def _load_from_disk(self) -> None:
        """Load the complete durable-job store or fail without replacing it."""
        with self._lock:
            if not self.storage_path.exists():
                self._jobs = {}
                return
            try:
                raw_text = self.storage_path.read_text(encoding="utf-8")
                if not raw_text.strip():
                    raise ValueError("Durable job store is empty")
                data = json.loads(raw_text)
                if not isinstance(data, dict):
                    raise ValueError("Durable job store root must be an object")
                records = data.get("jobs")
                if not isinstance(records, list):
                    raise ValueError("Durable job store must contain a jobs array")
                loaded = {}
                for index, record in enumerate(records):
                    if not isinstance(record, dict):
                        raise ValueError(f"Job record {index} is not an object")
                    job = DurableJob.from_dict(record)
                    if job.job_id in loaded:
                        raise ValueError(f"Duplicate job ID: {job.job_id}")
                    loaded[job.job_id] = job
                self._jobs = loaded
            except Exception as exc:
                logger.exception("Refusing to load invalid durable job store: %s", self.storage_path)
                raise RuntimeError(
                    f"Durable job store could not be loaded safely: {self.storage_path}"
                ) from exc

    def _save_to_disk(self) -> None:
        """Atomically persist durable jobs and propagate storage failures."""
        with self._lock:
            payload = {
                "version": "1.0",
                "updated_at": time.time(),
                "total_jobs": len(self._jobs),
                "jobs": [job.to_dict() for job in self._jobs.values()],
            }
            tmp_path = self.storage_path.with_suffix(".tmp")
            try:
                tmp_path.write_text(
                    json.dumps(payload, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                os.replace(tmp_path, self.storage_path)
            except Exception as exc:
                logger.exception("Failed to persist durable jobs to %s", self.storage_path)
                raise RuntimeError(
                    f"Failed to persist durable jobs to {self.storage_path}"
                ) from exc

    # -------------------------------------------------------------------------
    # JOB LIFECYCLE & SUBMISSION
    # -------------------------------------------------------------------------

    def submit_job(
        self,
        query: str,
        correlation_id: Optional[str] = None,
        job_type: str = "extended",
        session_id: Optional[str] = None,
        time_budget_s: float = 600.0,
        metadata: Optional[Dict[str, Any]] = None,
        execution_handler: Optional[Callable[[DurableJob, threading.Event], Dict[str, Any]]] = None,
    ) -> DurableJob:
        """
        Submit a new durable job.
        If a job with correlation_id is already active or recently completed, returns the existing job.
        """
        with self._lock:
            if self._is_shutting_down or self._is_shutdown:
                raise RuntimeError("DurableJobManager is shutting down; cannot accept new jobs.")

            # Idempotency check: deduplicate requests
            if correlation_id:
                for existing in self._jobs.values():
                    if existing.correlation_id == correlation_id:
                        if existing.status.is_active():
                            logger.info("Found active job for correlation %s: %s", correlation_id, existing.job_id)
                            return existing
                        # If completed within the last 5 minutes, return existing result
                        if existing.status == JobState.COMPLETED and (time.time() - (existing.completed_at or 0)) < 300:
                            logger.info("Found recent completed job for correlation %s: %s", correlation_id, existing.job_id)
                            return existing

            # Resolve execution handler if not explicitly provided
            handler = execution_handler
            if handler is None:
                reg = self._handler_registry.get(job_type)
                if reg is not None:
                    handler = reg.handler

            # Create new job
            job = DurableJob.create(
                query=query,
                correlation_id=correlation_id,
                job_type=job_type,
                session_id=session_id,
                time_budget_s=time_budget_s,
                metadata=metadata,
            )
            self._jobs[job.job_id] = job
            cancel_event = threading.Event() if handler else None
            if cancel_event is not None:
                self._cancellation_events[job.job_id] = cancel_event
            try:
                self._save_to_disk()
            except Exception:
                self._jobs.pop(job.job_id, None)
                self._cancellation_events.pop(job.job_id, None)
                self._cancellation_reasons.pop(job.job_id, None)
                raise

            # Launch in background thread if handler provided
            if handler and cancel_event is not None:
                future = self._executor.submit(self._run_job_wrapper, job.job_id, handler, cancel_event)
                self._active_futures[job.job_id] = future

            return job

    def _run_job_wrapper(
        self,
        job_id: str,
        handler: Callable[[DurableJob, threading.Event], Dict[str, Any]],
        cancel_event: threading.Event,
    ) -> None:
        """Run a handler and enforce valid results and terminal-state integrity."""
        job = self.get_job(job_id)
        if not job:
            return

        with self._lock:
            if job.status in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                return
            job.status = JobState.RUNNING
            job.started_at = time.time()
            job.add_progress("running", 0.05, "Job execution started")
            self._save_to_disk()

        try:
            if cancel_event.is_set():
                with self._lock:
                    if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                        reason = self._cancellation_reasons.get(job_id, "Cancelled prior to execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                        self._save_to_disk()
                return

            result = handler(job, cancel_event)

            if cancel_event.is_set():
                with self._lock:
                    if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                        reason = self._cancellation_reasons.get(job_id, "Cancelled during execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                        self._save_to_disk()
                return

            if not isinstance(result, dict):
                raise TypeError(
                    f"Execution handler must return dict, got {type(result).__name__}"
                )

            result_payload = dict(result)
            artifacts = result_payload.pop("artifacts", None)
            with self._lock:
                if job.status in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                    return
                job.mark_completed(result_payload, artifacts=artifacts)
                self._save_to_disk()

        except TimeoutError as exc:
            with self._lock:
                if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                    if cancel_event.is_set():
                        reason = self._cancellation_reasons.get(job_id, "Cancelled during execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                    else:
                        job.mark_failed(str(exc), FailureClassification.TIMEOUT)
                    self._save_to_disk()
        except Exception as exc:
            with self._lock:
                if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                    if cancel_event.is_set():
                        reason = self._cancellation_reasons.get(job_id, "Cancelled during execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                    else:
                        job.mark_failed(
                            f"{type(exc).__name__}: {str(exc)}",
                            FailureClassification.EXECUTION_ERROR,
                        )
                    self._save_to_disk()
        finally:
            with self._lock:
                self._cancellation_events.pop(job_id, None)
                self._cancellation_reasons.pop(job_id, None)
                self._active_futures.pop(job_id, None)

    def _run_resume_job_wrapper(
        self,
        job_id: str,
        resume_handler: Callable[[DurableJob, JobCheckpoint, threading.Event], Dict[str, Any]],
        checkpoint: JobCheckpoint,
        cancel_event: threading.Event,
    ) -> None:
        """Run a resume handler from an execution checkpoint."""
        job = self.get_job(job_id)
        if not job:
            return

        with self._lock:
            if job.status in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                return
            job.status = JobState.RUNNING
            job.add_progress(
                "resuming",
                job.progress,
                f"Resuming execution from checkpoint step {checkpoint.step_index} ('{checkpoint.step_name}')",
            )
            self._save_to_disk()

        try:
            if cancel_event.is_set():
                with self._lock:
                    if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                        reason = self._cancellation_reasons.get(job_id, "Cancelled prior to resumed execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                        self._save_to_disk()
                return

            result = resume_handler(job, checkpoint, cancel_event)

            if cancel_event.is_set():
                with self._lock:
                    if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                        reason = self._cancellation_reasons.get(job_id, "Cancelled during resumed execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                        self._save_to_disk()
                return

            if not isinstance(result, dict):
                raise TypeError(
                    f"Resume handler must return dict, got {type(result).__name__}"
                )

            result_payload = dict(result)
            artifacts = result_payload.pop("artifacts", None)
            with self._lock:
                if job.status in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                    return
                job.mark_completed(result_payload, artifacts=artifacts)
                self._save_to_disk()

        except TimeoutError as exc:
            with self._lock:
                if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                    if cancel_event.is_set():
                        reason = self._cancellation_reasons.get(job_id, "Cancelled during resumed execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                    else:
                        job.mark_failed(str(exc), FailureClassification.TIMEOUT)
                    self._save_to_disk()
        except Exception as exc:
            with self._lock:
                if job.status not in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED):
                    if cancel_event.is_set():
                        reason = self._cancellation_reasons.get(job_id, "Cancelled during resumed execution")
                        if self._is_shutting_down or "shutdown" in reason.lower():
                            job.mark_interrupted_by_shutdown(reason)
                        else:
                            job.mark_cancelled(reason)
                    else:
                        job.mark_failed(
                            f"{type(exc).__name__}: {str(exc)}",
                            FailureClassification.EXECUTION_ERROR,
                        )
                    self._save_to_disk()
        finally:
            with self._lock:
                self._cancellation_events.pop(job_id, None)
                self._cancellation_reasons.pop(job_id, None)
                self._active_futures.pop(job_id, None)

    # -------------------------------------------------------------------------
    # PROGRESS & CHECKPOINTING API (CALLED BY WORKERS)
    # -------------------------------------------------------------------------

    def update_progress(self, job_id: str, stage: str, progress: float, message: str) -> None:
        """Record progress from a worker thread."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status.is_active():
                job.add_progress(stage, progress, message)
                self._save_to_disk()

    def record_checkpoint(
        self,
        job_id: str,
        step_index: int,
        step_name: str,
        completed_steps: List[str],
        pending_steps: List[str],
        step_outputs: Optional[Dict[str, Any]] = None,
        state_summary: str = "",
    ) -> Optional[JobCheckpoint]:
        """Record an execution checkpoint from a worker thread."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status.is_active():
                ckpt = job.create_checkpoint(
                    step_index=step_index,
                    step_name=step_name,
                    completed_steps=completed_steps,
                    pending_steps=pending_steps,
                    step_outputs=step_outputs,
                    state_summary=state_summary,
                )
                self._save_to_disk()
                return ckpt
            return None

    def record_telemetry(
        self,
        job_id: str,
        model_used: Optional[str] = None,
        inference_s: float = 0.0,
        prompt_eval_s: float = 0.0,
        tool_s: float = 0.0,
        tools_used: Optional[List[str]] = None,
    ) -> None:
        """Record telemetry metrics from inference and tools."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                if model_used:
                    job.model_used = model_used
                job.inference_duration_s += inference_s
                job.prompt_eval_duration_s += prompt_eval_s
                job.tool_duration_s += tool_s
                if tools_used:
                    for t in tools_used:
                        if t not in job.tools_used:
                            job.tools_used.append(t)
                self._save_to_disk()

    # -------------------------------------------------------------------------
    # CANCELLATION
    # -------------------------------------------------------------------------

    def cancel_job(self, job_id: str, reason: str = "Cancelled by user") -> bool:
        """Signal and cancel an active job."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status.is_terminal():
                return False

            cancel_event = self._cancellation_events.get(job_id)
            if cancel_event is not None:
                if not cancel_event.is_set():
                    self._cancellation_reasons[job_id] = reason
                    cancel_event.set()
                    job.add_progress(
                        "cancellation_requested",
                        job.progress,
                        f"Cancellation requested: {reason}",
                    )
                    self._save_to_disk()
                return True

            # No worker exists to acknowledge the request, so cancel immediately.
            job.mark_cancelled(reason)
            self._save_to_disk()
            return True

    # -------------------------------------------------------------------------
    # GRACEFUL SHUTDOWN (MANDATORY REQUIREMENT)
    # -------------------------------------------------------------------------

    def shutdown(self, timeout: float = 5.0) -> Dict[str, Any]:
        """
        Gracefully shut down the durable job manager:
        1. Stop accepting new jobs.
        2. Signal cooperative cancellation/interruption to active workers.
        3. Wait up to timeout seconds for workers to reach safe boundaries.
        4. Mark any unstopped active jobs as interrupted without destroying checkpoints.
        5. Atomically persist all states.
        6. Explicitly shut down executor.
        7. Idempotent and safe when called repeatedly.
        """
        with self._lock:
            if self._is_shutdown:
                return {"status": "already_shutdown", "interrupted_jobs": []}
            self._is_shutting_down = True

            # Signal cooperative cancellation to all active workers
            for job_id, cancel_event in list(self._cancellation_events.items()):
                self._cancellation_reasons[job_id] = "Interrupted by application shutdown"
                cancel_event.set()

            active_futures = list(self._active_futures.values())

        # Wait for workers outside the lock so they can acquire self._lock to finish checkpoints
        if active_futures:
            concurrent.futures.wait(active_futures, timeout=max(0.1, timeout))

        interrupted = []
        with self._lock:
            # Check for any jobs that remain non-terminal
            for job_id, job in self._jobs.items():
                if job.status.is_active():
                    latest_ckpt = job.get_latest_checkpoint()
                    ckpt_info = (
                        f"step {latest_ckpt.step_index} ('{latest_ckpt.step_name}')"
                        if latest_ckpt else "none"
                    )
                    job.mark_interrupted_by_shutdown(
                        f"Execution interrupted by graceful application shutdown at stage '{job.current_stage}' (checkpoint: {ckpt_info})."
                    )
                    interrupted.append(job_id)

            self._save_to_disk()
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._is_shutdown = True
            self._active_futures.clear()

        return {"status": "shutdown_completed", "interrupted_jobs": interrupted}

    # -------------------------------------------------------------------------
    # RESTARTS & RECOVERY (MANDATORY REQUIREMENT)
    # -------------------------------------------------------------------------

    def perform_startup_recovery(
        self,
        resume_handler: Optional[Callable] = None,
        fallback_resume_handler: Optional[Callable] = None,
    ) -> List[Dict[str, Any]]:
        """
        Scans all stored jobs on backend startup.
        Any job that was active when the process died was interrupted.
        If a registered resume handler exists, the job is resumable,
        a valid checkpoint exists, and retry budget remains:
            -> Resume execution from checkpoint.
        Otherwise:
            -> Mark FAILED with INTERRUPTED_BY_RESTART truthfully.
        """
        effective_fallback = fallback_resume_handler if fallback_resume_handler is not None else resume_handler
        reports = []
        with self._lock:
            if self._is_shutting_down or self._is_shutdown:
                logger.warning("Refusing startup recovery while manager is shutting down.")
                return []

            for job in list(self._jobs.values()):
                if not job.status.is_active():
                    continue

                if job.job_id in self._active_futures:
                    logger.info("Job %s already has an active execution worker; skipping duplicate recovery.", job.job_id)
                    continue

                checkpoint = job.get_latest_checkpoint()
                checkpoint_info = (
                    f"step {checkpoint.step_index} ('{checkpoint.step_name}')"
                    if checkpoint else "none"
                )
                previous_state = job.status.value

                # Validate checkpoint structural integrity
                is_valid_checkpoint = (
                    checkpoint is not None
                    and isinstance(checkpoint.step_index, int)
                    and checkpoint.step_index >= 1
                    and bool(checkpoint.step_name)
                    and isinstance(checkpoint.completed_steps, list)
                    and len(checkpoint.completed_steps) > 0
                )

                # Look up typed handler registration
                registration = self._handler_registry.get(job.job_type)
                effective_resume_handler = None
                can_resume = False

                if registration is not None and registration.can_resume and registration.resume_handler is not None:
                    effective_resume_handler = registration.resume_handler
                    can_resume = True
                elif effective_fallback is not None:
                    effective_resume_handler = effective_fallback
                    can_resume = True

                # Verify resumability preconditions:
                # 1. Registered handler declares can_resume=True
                # 2. Structurally valid checkpoint exists
                # 3. Retry budget is not exhausted
                if (
                    can_resume
                    and effective_resume_handler is not None
                    and is_valid_checkpoint
                    and job.retry_count < job.max_retries
                ):
                    # Resume from checkpoint
                    job.status = JobState.RECOVERING
                    job.retry_count += 1
                    job.add_progress(
                        "recovering",
                        job.progress,
                        f"Recovered after application restart. Resuming from checkpoint ({checkpoint_info}), retry {job.retry_count}/{job.max_retries}.",
                    )
                    cancel_event = threading.Event()
                    self._cancellation_events[job.job_id] = cancel_event
                    future = self._executor.submit(
                        self._run_resume_job_wrapper,
                        job.job_id,
                        effective_resume_handler,
                        checkpoint,
                        cancel_event,
                    )
                    self._active_futures[job.job_id] = future
                    reports.append({
                        "job_id": job.job_id,
                        "action": "resumed",
                        "previous_state": previous_state,
                        "checkpoint": checkpoint_info,
                        "retry_count": job.retry_count,
                        "resume_supported": True,
                    })
                else:
                    # Fail closed with INTERRUPTED_BY_RESTART
                    if job.retry_count >= job.max_retries:
                        reason = f"Retry budget exhausted ({job.retry_count}/{job.max_retries})."
                    elif (checkpoint is None or not is_valid_checkpoint) and can_resume:
                        reason = "No valid or usable checkpoint available to resume from."
                    else:
                        reason = "Automatic checkpoint continuation is not supported for this job type."

                    job.mark_interrupted_by_restart(
                        f"Execution was interrupted by application restart at '{job.current_stage}' (checkpoint: {checkpoint_info}). {reason}"
                    )
                    reports.append({
                        "job_id": job.job_id,
                        "action": "marked_failed_interrupted",
                        "previous_state": previous_state,
                        "checkpoint": checkpoint_info,
                        "retry_count": job.retry_count,
                        "resume_supported": False,
                        "reason": reason,
                    })

            if reports:
                self._save_to_disk()
        return reports

    # -------------------------------------------------------------------------
    # QUERY ACCESSORS
    # -------------------------------------------------------------------------

    def get_job(self, job_id: str) -> Optional[DurableJob]:
        """Retrieve job by unique ID."""
        with self._lock:
            return self._jobs.get(job_id)

    def get_job_by_correlation(self, correlation_id: str) -> Optional[DurableJob]:
        """Retrieve job by client correlation / idempotency ID."""
        with self._lock:
            for job in self._jobs.values():
                if job.correlation_id == correlation_id:
                    return job
            return None

    def list_jobs(
        self,
        status: Optional[str] = None,
        job_type: Optional[str] = None,
        limit: int = 50,
    ) -> List[DurableJob]:
        """List jobs matching optional status or job_type filters, newest first."""
        with self._lock:
            matches = list(self._jobs.values())
            if status:
                matches = [j for j in matches if j.status.value == status]
            if job_type:
                matches = [j for j in matches if j.job_type == job_type]
            matches.sort(key=lambda j: j.created_at, reverse=True)
            return matches[:limit]


# Global accessor
def get_durable_job_manager() -> DurableJobManager:
    """Return the global process-level DurableJobManager."""
    return DurableJobManager.get_instance()
