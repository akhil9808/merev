"""
Nexora AI OS — Automation / LearningScheduler
==============================================
Background scheduler that drives periodic autonomous learning cycles.

Uses only threading + time.sleep — no external scheduler dependencies.

The scheduler pulls jobs from a LearningQueue and calls a user-supplied
callback for each job.  The callback signature is:

    callback(source_type: str, source_url: str) -> None

Safe shutdown is handled via a threading.Event so the sleep loop wakes
immediately on stop() rather than waiting out the full interval.
"""

from __future__ import annotations

import threading
import time
from typing import Callable


_DEFAULT_INTERVAL = 60   # seconds between cycles


class LearningScheduler:

    def __init__(
        self,
        queue,
        callback:        Callable[[str, str], None],
        interval_seconds: int = _DEFAULT_INTERVAL,
    ):
        """
        Parameters
        ----------
        queue            : LearningQueue instance
        callback         : Called with (source_type, source_url) per job
        interval_seconds : Seconds to sleep between learning cycles
        """

        self._queue    = queue
        self._callback = callback
        self._interval = interval_seconds

        self._stop_event  = threading.Event()
        self._thread:      threading.Thread | None = None

        self._cycles_run  = 0
        self._jobs_run    = 0
        self._started_at: float | None = None

        print(
            "[LearningScheduler] Ready — interval:",
            interval_seconds,
            "s",
        )

    # ---------------------------------------------------------
    # START
    # ---------------------------------------------------------

    def start(self):
        """
        Start the background scheduling thread.
        Calling start() when already running is a no-op.
        """

        if self._thread is not None and self._thread.is_alive():
            print(
                "[LearningScheduler] Already running — ignoring start()"
            )
            return

        self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._run_loop,
            name="LearningScheduler",
            daemon=True,
        )

        self._started_at = time.time()
        self._thread.start()

        print(
            "[LearningScheduler] Started"
        )

    # ---------------------------------------------------------
    # STOP
    # ---------------------------------------------------------

    def stop(
        self,
        timeout: float = 10.0,
    ):
        """
        Signal the scheduler to stop and wait for the thread to exit.
        """

        if self._thread is None:
            return

        print(
            "[LearningScheduler] Stopping…"
        )

        self._stop_event.set()

        self._thread.join(
            timeout=timeout
        )

        if self._thread.is_alive():
            print(
                "[LearningScheduler] Thread did not exit within timeout"
            )
        else:
            print(
                "[LearningScheduler] Stopped"
            )

        self._thread = None

    # ---------------------------------------------------------
    # RUN CYCLE
    # ---------------------------------------------------------

    def run_cycle(self):
        """
        Execute one learning cycle synchronously.

        Pulls all pending jobs from the queue and invokes the callback
        for each.  This method can be called directly for testing.
        """
        from core.runtime.resource_lifecycle import get_lifecycle_registry

        with get_lifecycle_registry().admitted_operation(
            operation="learning_scheduler_cycle",
            estimated_ram_mb=120.0,
            priority="low",
        ) as lease:
            if not lease.admitted:
                print(f"[LearningScheduler] Cycle deferred due to memory budget: {lease.reason}")
                return
            self._run_cycle_admitted()

    def _run_cycle_admitted(self):

        pending = self._queue.get_pending()

        if not pending:
            print(
                "[LearningScheduler] Cycle: no pending jobs"
            )
            self._cycles_run += 1
            return

        print(
            "[LearningScheduler] Cycle: processing",
            len(pending),
            "jobs",
        )

        for job in pending:

            if self._stop_event.is_set():
                print(
                    "[LearningScheduler] Cycle interrupted by stop signal"
                )
                break

            source_type = job.get(
                "source_type", ""
            )

            source_url = job.get(
                "source_url", ""
            )

            try:

                self._callback(
                    source_type,
                    source_url,
                )

                self._jobs_run += 1

            except Exception as e:

                print(
                    "[LearningScheduler] Callback error:",
                    e,
                )

        self._cycles_run += 1

    # ---------------------------------------------------------
    # IS RUNNING
    # ---------------------------------------------------------

    def is_running(self) -> bool:

        return (
            self._thread is not None
            and self._thread.is_alive()
        )

    # ---------------------------------------------------------
    # INTERNAL LOOP
    # ---------------------------------------------------------

    def _run_loop(self):

        print(
            "[LearningScheduler] Loop started"
        )

        while not self._stop_event.is_set():

            try:
                self.run_cycle()
            except Exception as e:
                print(
                    "[LearningScheduler] Loop error:",
                    e,
                )

            # Sleep in short increments so stop() wakes us promptly
            elapsed = 0

            while (
                elapsed < self._interval
                and not self._stop_event.is_set()
            ):
                time.sleep(1)
                elapsed += 1

        print(
            "[LearningScheduler] Loop exited"
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        uptime = 0

        if self._started_at is not None:
            uptime = int(
                time.time() - self._started_at
            )

        return {
            "running":      self.is_running(),
            "interval_s":   self._interval,
            "cycles_run":   self._cycles_run,
            "jobs_run":     self._jobs_run,
            "uptime_s":     uptime,
        }
