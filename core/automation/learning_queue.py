"""
Nexora AI OS — Automation / LearningQueue
==========================================
Persistent priority queue for autonomous learning jobs.

Jobs are stored in data/learning_queue.json and survive process restarts.
Priority ordering: high > normal > low.
Within the same priority, FIFO ordering is preserved.
Duplicate URLs are rejected at enqueue time.
Failed jobs are kept in the queue (status="failed") up to MAX_RETRY=3.
"""

from __future__ import annotations

import json
import os
import time
import uuid


_QUEUE_PATH = os.path.join(
    "data",
    "learning_queue.json"
)

_MAX_RETRY = 3
DEFAULT_MAX_PENDING_JOBS = int(os.environ.get("MEREV_MAX_LEARNING_QUEUE_PENDING", "200"))

_PRIORITY_ORDER = {
    "high":   0,
    "normal": 1,
    "low":    2,
}


class LearningQueue:

    def __init__(self, max_pending_jobs: int = DEFAULT_MAX_PENDING_JOBS):

        self._max_pending_jobs = max(1, int(max_pending_jobs))

        os.makedirs(
            os.path.dirname(
                _QUEUE_PATH
            ),
            exist_ok=True,
        )

        self.jobs = self._load()

        print(
            "[LearningQueue] Ready —",
            len(self.jobs),
            "jobs loaded",
        )

    # ---------------------------------------------------------
    # LOAD
    # ---------------------------------------------------------

    def _load(self) -> list:

        if not os.path.exists(
            _QUEUE_PATH
        ):
            return []

        try:

            with open(
                _QUEUE_PATH,
                "r",
                encoding="utf-8",
            ) as f:

                data = json.load(f)

            if isinstance(data, list):
                return data

            return []

        except Exception as e:

            print(
                "[LearningQueue] Load failed:",
                e,
            )

            return []

    # ---------------------------------------------------------
    # SAVE
    # ---------------------------------------------------------

    def _save(self):

        try:

            with open(
                _QUEUE_PATH,
                "w",
                encoding="utf-8",
            ) as f:

                json.dump(
                    self.jobs,
                    f,
                    indent=2,
                )

        except Exception as e:

            print(
                "[LearningQueue] Save failed:",
                e,
            )

    # ---------------------------------------------------------
    # ADD
    # ---------------------------------------------------------

    def pending_count(self) -> int:
        return sum(
            1 for j in self.jobs
            if j.get("status") in ("pending", "processing")
        )

    def add_with_status(
        self,
        source_type: str,
        source_url:  str,
        priority:    str = "normal",
    ) -> dict:
        """
        Enqueue a new learning job and return structured status so callers
        can distinguish duplicates from queue capacity rejections.
        """
        if priority not in _PRIORITY_ORDER:
            priority = "normal"

        # Deduplication — reject pending/processing duplicates
        for job in self.jobs:
            if (
                job["source_url"] == source_url
                and job["status"] in ("pending", "processing")
            ):
                print("[LearningQueue] Duplicate rejected:", source_url)
                return {
                    "enqueued": False,
                    "status": "duplicate",
                    "reason": "Job already pending or processing",
                }

        active_pending = self.pending_count()
        if active_pending >= self._max_pending_jobs:
            print(
                f"[LearningQueue] Queue full ({active_pending}/{self._max_pending_jobs}); "
                f"rejected: {source_url}"
            )
            return {
                "enqueued": False,
                "status": "queue_full",
                "reason": f"Pending queue limit reached ({active_pending}/{self._max_pending_jobs})",
            }

        job = {
            "job_id":      str(uuid.uuid4()),
            "source_type": source_type,
            "source_url":  source_url,
            "priority":    priority,
            "added_at":    time.time(),
            "retry_count": 0,
            "status":      "pending",
        }

        self.jobs.append(job)
        self._save()

        print(
            "[LearningQueue] Enqueued:",
            source_type,
            source_url,
            f"({priority})",
        )
        return {
            "enqueued": True,
            "status": "enqueued",
            "job_id": job["job_id"],
        }

    def add(
        self,
        source_type: str,
        source_url:  str,
        priority:    str = "normal",
    ) -> bool:
        """
        Enqueue a new learning job.

        Returns True if added, False if duplicate or queue is full.
        Priority must be 'high', 'normal', or 'low'.
        """
        return bool(
            self.add_with_status(
                source_type=source_type,
                source_url=source_url,
                priority=priority,
            ).get("enqueued")
        )

    # ---------------------------------------------------------
    # POP NEXT
    # ---------------------------------------------------------

    def pop_next(self) -> dict | None:
        """
        Return the highest-priority pending job and mark it
        as 'processing'.  Returns None if queue is empty.
        """

        pending = [
            j for j in self.jobs
            if j["status"] == "pending"
        ]

        if not pending:
            return None

        pending.sort(
            key=lambda j: (
                _PRIORITY_ORDER.get(
                    j.get("priority", "normal"),
                    1,
                ),
                j["added_at"],
            )
        )

        job = pending[0]
        job["status"] = "processing"

        self._save()

        return job

    # ---------------------------------------------------------
    # MARK COMPLETE
    # ---------------------------------------------------------

    def mark_complete(
        self,
        job_id: str,
    ):
        """
        Mark a processing job as completed.
        """

        for job in self.jobs:

            if job["job_id"] == job_id:

                job["status"] = "completed"
                job["completed_at"] = time.time()

                self._save()
                return

        print(
            "[LearningQueue] mark_complete: job_id not found:",
            job_id,
        )

    # ---------------------------------------------------------
    # MARK FAILED
    # ---------------------------------------------------------

    def mark_failed(
        self,
        job_id: str,
        error:  str = "",
    ):
        """
        Mark a processing job as failed.
        If retry_count < MAX_RETRY, reset to pending for retry.
        Otherwise leave as permanently failed.
        """

        for job in self.jobs:

            if job["job_id"] == job_id:

                job["retry_count"] = (
                    job.get("retry_count", 0) + 1
                )

                job["last_error"] = error
                job["failed_at"]  = time.time()

                if job["retry_count"] < _MAX_RETRY:
                    job["status"] = "pending"
                    print(
                        "[LearningQueue] Job will retry"
                        f" ({job['retry_count']}/{_MAX_RETRY}):",
                        job["source_url"],
                    )
                else:
                    job["status"] = "failed"
                    print(
                        "[LearningQueue] Job permanently failed:",
                        job["source_url"],
                    )

                self._save()
                return

        print(
            "[LearningQueue] mark_failed: job_id not found:",
            job_id,
        )

    # ---------------------------------------------------------
    # GET PENDING
    # ---------------------------------------------------------

    def get_pending(self) -> list:
        """
        Return all jobs with status 'pending', sorted by priority.
        """

        pending = [
            j for j in self.jobs
            if j["status"] == "pending"
        ]

        pending.sort(
            key=lambda j: (
                _PRIORITY_ORDER.get(
                    j.get("priority", "normal"),
                    1,
                ),
                j["added_at"],
            )
        )

        return pending

    # ---------------------------------------------------------
    # CLEAR
    # ---------------------------------------------------------

    def clear(self):
        """
        Remove all jobs from the queue (including failed).
        """

        self.jobs = []
        self._save()

        print(
            "[LearningQueue] Cleared"
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        status_counts: dict[str, int] = {}

        for job in self.jobs:

            s = job.get("status", "unknown")
            status_counts[s] = (
                status_counts.get(s, 0) + 1
            )

        return {
            "total":      len(self.jobs),
            "pending":    status_counts.get("pending",    0),
            "processing": status_counts.get("processing", 0),
            "completed":  status_counts.get("completed",  0),
            "failed":     status_counts.get("failed",     0),
        }
