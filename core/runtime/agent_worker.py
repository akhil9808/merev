import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.runtime_limits import (
    RuntimeLimits
)

from core.runtime.task_runtime import (
    TaskRuntime
)


@dataclass
class WorkerResult:

    success: bool

    worker_name: str

    task_id: str

    output: Any = None

    error: str = ""

    started_at: float = field(
        default_factory=time.time
    )

    completed_at: float = 0.0

    duration_seconds: float = 0.0

    heartbeat_count: int = 0

    metadata: dict = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # SERIALIZE
    # ---------------------------------------------------------

    def to_dict(self):

        return {
            "success": self.success,
            "worker_name": self.worker_name,
            "task_id": self.task_id,
            "output": self.output,
            "error": self.error,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_seconds": self.duration_seconds,
            "heartbeat_count": self.heartbeat_count,
            "metadata": self.metadata,
        }


class AgentWorker:

    def __init__(
        self,
        worker_name: str,
        callable_fn: Callable,
        heartbeat_interval: int = RuntimeLimits.HEARTBEAT_INTERVAL_SECONDS,
        metadata: Optional[dict] = None,
    ):

        self.worker_name = worker_name

        self.callable_fn = callable_fn

        self.heartbeat_interval = (
            heartbeat_interval
        )

        self.metadata = metadata or {}

    # ---------------------------------------------------------
    # HEARTBEAT WRAPPER
    # ---------------------------------------------------------

    def _send_heartbeat(
        self,
        kernel: RuntimeKernel,
        runtime: TaskRuntime,
    ):

        try:

            kernel.heartbeat(runtime)

        except Exception as e:

            print(
                "[AgentWorker] "
                f"Heartbeat failed: {e}"
            )

    # ---------------------------------------------------------
    # EXECUTE
    # ---------------------------------------------------------

    def execute(
        self,
        runtime: TaskRuntime,
        kernel: RuntimeKernel,
        *args,
        **kwargs,
    ):

        started_at = time.time()

        last_heartbeat = started_at

        heartbeat_count = 0

        result = WorkerResult(
            success=False,
            worker_name=self.worker_name,
            task_id=runtime.task_id,
            started_at=started_at,
            metadata=dict(self.metadata),
        )

        try:

            print(
                "[AgentWorker] "
                f"Starting: {self.worker_name} "
                f"({runtime.task_id})"
            )

            output = self.callable_fn(
                runtime,
                *args,
                **kwargs,
            )

            now = time.time()

            if (
                now - last_heartbeat
                >= self.heartbeat_interval
            ):

                self._send_heartbeat(
                    kernel,
                    runtime
                )

                last_heartbeat = now

                heartbeat_count += 1

            result.success = True

            result.output = output

            result.completed_at = time.time()

            result.duration_seconds = (
                result.completed_at - started_at
            )

            result.heartbeat_count = (
                heartbeat_count
            )

            print(
                "[AgentWorker] "
                f"Completed: {self.worker_name} "
                f"in {result.duration_seconds:.2f}s"
            )

        except Exception as e:

            traceback.print_exc()

            result.success = False

            result.error = str(e)

            result.completed_at = time.time()

            result.duration_seconds = (
                result.completed_at - started_at
            )

            result.heartbeat_count = (
                heartbeat_count
            )

            print(
                "[AgentWorker] "
                f"Failed: {self.worker_name} "
                f"- {e}"
            )

        return result

    # ---------------------------------------------------------
    # BUILD CALLABLE
    # ---------------------------------------------------------

    def as_callable(
        self,
        kernel: RuntimeKernel,
    ):

        def _wrapped(
            runtime: TaskRuntime,
            *args,
            **kwargs,
        ):

            return self.execute(
                runtime,
                kernel,
                *args,
                **kwargs,
            )

        _wrapped.__name__ = self.worker_name

        return _wrapped
