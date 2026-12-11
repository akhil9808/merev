import time
from typing import Callable, Dict, Optional

from core.runtime.runtime_executor import (
    RuntimeExecutor
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.runtime_limits import (
    RuntimeLimits
)

from core.runtime.runtime_queue import (
    RuntimeQueue,
    QueuedTask,
)


class RuntimeScheduler:

    def __init__(
        self,
        kernel: RuntimeKernel,
        queue: RuntimeQueue,
        max_concurrent: int = RuntimeLimits.MAX_CONCURRENT_RUNTIMES,
    ):

        self.kernel = kernel

        self.queue = queue

        self.executor = RuntimeExecutor(
            kernel
        )

        self.max_concurrent = max_concurrent

        self._worker_registry: Dict[
            str, Callable
        ] = {}

    # ---------------------------------------------------------
    # REGISTER WORKER
    # ---------------------------------------------------------

    def register_worker(
        self,
        worker_name: str,
        callable_fn: Callable,
    ):

        self._worker_registry[
            worker_name
        ] = callable_fn

        print(
            "[RuntimeScheduler] "
            f"Registered worker: {worker_name}"
        )

    # ---------------------------------------------------------
    # ACTIVE COUNT
    # ---------------------------------------------------------

    def _active_count(self):

        return len(
            self.kernel.active_runtimes()
        )

    # ---------------------------------------------------------
    # CAN DISPATCH
    # ---------------------------------------------------------

    def _can_dispatch(self):

        return (
            self._active_count()
            < self.max_concurrent
        )

    # ---------------------------------------------------------
    # DISPATCH TASK
    # ---------------------------------------------------------

    def _dispatch_task(
        self,
        task: QueuedTask,
    ):

        worker_fn = self._worker_registry.get(
            task.worker_name
        )

        if not worker_fn:

            error = (
                f"Worker not found: "
                f"{task.worker_name}"
            )

            print(
                "[RuntimeScheduler] "
                f"{error}"
            )

            self.queue.mark_failed(
                task.task_id,
                error
            )

            return {
                "success": False,
                "error": error,
            }

        print(
            "[RuntimeScheduler] "
            f"Dispatching: {task.task_id} "
            f"via {task.worker_name}"
        )

        result = self.executor.execute(
            task.agent_name,
            worker_fn,
            *task.args,
            metadata=task.metadata,
            **task.kwargs,
        )

        if result.get("success"):

            self.queue.mark_completed(
                task.task_id
            )

            print(
                "[RuntimeScheduler] "
                f"Completed: {task.task_id}"
            )

        else:

            error = result.get(
                "error",
                "Unknown error"
            )

            self.queue.mark_failed(
                task.task_id,
                error
            )

            print(
                "[RuntimeScheduler] "
                f"Failed: {task.task_id} "
                f"- {error}"
            )

        return result

    # ---------------------------------------------------------
    # TICK
    # ---------------------------------------------------------
    def tick(self):

        dispatched = 0

        while self._can_dispatch():

            task = self.queue.dequeue()

            if task is None:

                break

            dispatched += 1

            self._dispatch_task(task)

            break

        return dispatched

    # ---------------------------------------------------------
    # RUN ONCE
    # ---------------------------------------------------------

    def run_once(self):

        pending = self.queue.pending_count()

        if pending == 0:

            return {
                "dispatched": 0,
                "pending": 0,
                "active": self._active_count(),
            }

        dispatched = self.tick()

        return {
            "dispatched": dispatched,
            "pending": self.queue.pending_count(),
            "active": self._active_count(),
        }

    # ---------------------------------------------------------
    # RUN LOOP
    # ---------------------------------------------------------

    def run_loop(
        self,
        poll_interval: int = RuntimeLimits.MONITOR_POLL_INTERVAL_SECONDS,
        max_iterations: Optional[int] = None,
    ):

        iteration = 0

        print(
            "[RuntimeScheduler] "
            "Starting scheduler loop..."
        )

        while True:

            if (
                max_iterations is not None
                and iteration >= max_iterations
            ):

                print(
                    "[RuntimeScheduler] "
                    "Max iterations reached. Stopping."
                )

                break

            result = self.run_once()

            print(
                "[RuntimeScheduler] "
                f"Tick #{iteration}: "
                f"dispatched={result['dispatched']} "
                f"pending={result['pending']} "
                f"active={result['active']}"
            )

            iteration += 1

            time.sleep(poll_interval)

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def status(self):

        return {
            "max_concurrent": self.max_concurrent,
            "active_runtimes": self._active_count(),
            "pending_tasks": self.queue.pending_count(),
            "registered_workers": list(
                self._worker_registry.keys()
            ),
        }
