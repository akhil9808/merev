import time

from core.runtime.runtime_registry import (
    RuntimeRegistry
)

from core.runtime.task_runtime import (
    TaskRuntime
)


class RuntimeRecovery:

    def __init__(
        self,
        registry: RuntimeRegistry = None,
    ):

        self._registry = (
            registry
            if registry is not None
            else RuntimeRegistry()
        )

    # ---------------------------------------------------------
    # RECOVER ACTIVE
    # ---------------------------------------------------------

    def recover_active_runtimes(self):

        recovered = []

        for task_id in self._registry.list_runtimes():

            runtime = self._registry.get_runtime(
                task_id
            )

            if not runtime:
                continue

            if runtime.status in [
                "completed",
                "failed",
            ]:
                continue

            recovered.append(runtime)

        return recovered

    # ---------------------------------------------------------
    # DETECT STALE
    # ---------------------------------------------------------

    def detect_stale_runtimes(
        self,
        stale_after_minutes: int = 30,
    ):

        stale = []

        now = time.time()

        for task_id in self._registry.list_runtimes():

            runtime = self._registry.get_runtime(
                task_id
            )

            if not runtime:
                continue

            if runtime.status in [
                "completed",
                "failed",
            ]:
                continue

            heartbeat = runtime.last_heartbeat

            if heartbeat <= 0:
                continue

            age_minutes = (
                now - heartbeat
            ) / 60

            if age_minutes >= stale_after_minutes:

                stale.append(runtime)

        return stale

    # ---------------------------------------------------------
    # MARK FAILED
    # ---------------------------------------------------------

    def mark_runtime_failed(
        self,
        runtime: TaskRuntime,
        reason: str,
    ):

        runtime.fail(reason)

        self._registry.update_runtime(
            runtime
        )

    # ---------------------------------------------------------
    # CLEANUP
    # ---------------------------------------------------------

    def cleanup_completed_runtimes(self):

        removed = []

        for task_id in list(
            self._registry.list_runtimes()
        ):

            runtime = self._registry.get_runtime(
                task_id
            )

            if not runtime:
                continue

            if runtime.status in [
                "completed",
                "failed",
            ]:

                self._registry.remove_runtime(
                    task_id
                )

                removed.append(task_id)

        return removed