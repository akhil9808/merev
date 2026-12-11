import time
from typing import List

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.runtime_limits import (
    RuntimeLimits
)

from core.runtime.runtime_recovery import (
    RuntimeRecovery
)

from core.runtime.runtime_registry import (
    RuntimeRegistry
)

from core.runtime.task_runtime import (
    TaskRuntime
)


class RuntimeMonitor:

    def __init__(
        self,
        kernel: RuntimeKernel,
        heartbeat_timeout: int = RuntimeLimits.HEARTBEAT_TIMEOUT_SECONDS,
        stuck_timeout_minutes: int = RuntimeLimits.STUCK_RUNTIME_MINUTES,
        registry: RuntimeRegistry = None,
        recovery: RuntimeRecovery = None,
    ):

        self.kernel = kernel

        self.heartbeat_timeout = (
            heartbeat_timeout
        )

        self.stuck_timeout_minutes = (
            stuck_timeout_minutes
        )

        self._registry = (
            registry
            if registry is not None
            else kernel.runtime_registry
        )

        self._recovery = (
            recovery
            if recovery is not None
            else kernel.recovery
        )

        self._warning_counts: dict = {}

    # ---------------------------------------------------------
    # DETECT HEARTBEAT FAILURES
    # ---------------------------------------------------------

    def detect_heartbeat_failures(self):

        failures = []

        now = time.time()

        for task_id in (
            self._registry.list_runtimes()
        ):

            runtime = (
                self._registry.get_runtime(
                    task_id
                )
            )

            if not runtime:
                continue

            if runtime.status not in [
                "running"
            ]:
                continue

            if runtime.last_heartbeat <= 0:
                continue

            elapsed = (
                now - runtime.last_heartbeat
            )

            if elapsed >= self.heartbeat_timeout:

                failures.append(runtime)

        return failures

    # ---------------------------------------------------------
    # DETECT STUCK RUNTIMES
    # ---------------------------------------------------------

    def detect_stuck_runtimes(self):

        stuck = []

        now = time.time()

        for task_id in (
            self._registry.list_runtimes()
        ):

            runtime = (
                self._registry.get_runtime(
                    task_id
                )
            )

            if not runtime:
                continue

            if runtime.status not in [
                "running",
                "created",
            ]:
                continue

            if runtime.started_at <= 0:
                continue

            elapsed_minutes = (
                now - runtime.started_at
            ) / 60

            if (
                elapsed_minutes
                >= self.stuck_timeout_minutes
            ):

                stuck.append(runtime)

        return stuck

    # ---------------------------------------------------------
    # EMIT WARNING
    # ---------------------------------------------------------

    def _emit_warning(
        self,
        runtime: TaskRuntime,
        warning_type: str,
        detail: str,
    ):

        task_id = runtime.task_id

        count = self._warning_counts.get(
            task_id, 0
        )

        if (
            count
            >= RuntimeLimits.MAX_WARNINGS_PER_RUNTIME
        ):

            return

        self._warning_counts[task_id] = (
            count + 1
        )

        payload = {
            "task_id": task_id,
            "warning_type": warning_type,
            "detail": detail,
            "warning_count": count + 1,
            "timestamp": time.time(),
        }

        print(
            "[RuntimeMonitor] "
            f"WARNING [{warning_type}] "
            f"{task_id}: {detail}"
        )

        self.kernel._publish_canonical_runtime_event(
            "runtime_warning",
            runtime,
            payload=payload,
        )

    # ---------------------------------------------------------
    # HANDLE HEARTBEAT FAILURES
    # ---------------------------------------------------------

    def _handle_heartbeat_failures(
        self,
        failures: List[TaskRuntime],
    ):

        for runtime in failures:

            self._emit_warning(
                runtime,
                "heartbeat_failure",
                (
                    f"No heartbeat for "
                    f"{self.heartbeat_timeout}s"
                )
            )

    # ---------------------------------------------------------
    # HANDLE STUCK RUNTIMES
    # ---------------------------------------------------------

    def _handle_stuck_runtimes(
        self,
        stuck: List[TaskRuntime],
    ):

        for runtime in stuck:

            self._emit_warning(
                runtime,
                "stuck_runtime",
                (
                    f"Running for "
                    f"{self.stuck_timeout_minutes}+ "
                    f"minutes"
                )
            )

            self._recovery.mark_runtime_failed(
                runtime,
                "Runtime stuck - monitor timeout"
            )

            self.kernel._publish_canonical_runtime_event(
                "runtime_failed",
                runtime,
            )

            print(
                "[RuntimeMonitor] "
                f"Marked stuck runtime failed: "
                f"{runtime.task_id}"
            )

    # ---------------------------------------------------------
    # POLL
    # ---------------------------------------------------------

    def poll(self):

        heartbeat_failures = (
            self.detect_heartbeat_failures()
        )

        stuck_runtimes = (
            self.detect_stuck_runtimes()
        )

        self._handle_heartbeat_failures(
            heartbeat_failures
        )

        self._handle_stuck_runtimes(
            stuck_runtimes
        )

        stale = (
            self._recovery
            .detect_stale_runtimes()
        )

        for runtime in stale:

            self._emit_warning(
                runtime,
                "stale_runtime",
                "No heartbeat within stale threshold"
            )

        return {
            "heartbeat_failures": len(
                heartbeat_failures
            ),
            "stuck_runtimes": len(
                stuck_runtimes
            ),
            "stale_runtimes": len(stale),
        }

    # ---------------------------------------------------------
    # RUN LOOP
    # ---------------------------------------------------------

    def run_loop(
        self,
        poll_interval: int = RuntimeLimits.MONITOR_POLL_INTERVAL_SECONDS,
        max_iterations: int = None,
    ):

        import time as _time

        iteration = 0

        print(
            "[RuntimeMonitor] "
            "Starting monitor loop..."
        )

        while True:

            if (
                max_iterations is not None
                and iteration >= max_iterations
            ):

                print(
                    "[RuntimeMonitor] "
                    "Max iterations reached. Stopping."
                )

                break

            result = self.poll()

            print(
                "[RuntimeMonitor] "
                f"Poll #{iteration}: "
                f"hb_failures={result['heartbeat_failures']} "
                f"stuck={result['stuck_runtimes']} "
                f"stale={result['stale_runtimes']}"
            )

            iteration += 1

            _time.sleep(poll_interval)

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self):

        active = (
            self.kernel.active_runtimes()
        )

        heartbeat_failures = (
            self.detect_heartbeat_failures()
        )

        stuck = self.detect_stuck_runtimes()

        return {
            "active_runtimes": len(active),
            "heartbeat_failures": len(
                heartbeat_failures
            ),
            "stuck_runtimes": len(stuck),
            "warning_counts": dict(
                self._warning_counts
            ),
        }
