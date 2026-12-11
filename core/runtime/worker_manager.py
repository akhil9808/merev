import time
from typing import Callable, Dict, List, Optional

from core.runtime.agent_worker import (
    AgentWorker,
    WorkerResult,
)

from core.runtime.runtime_executor import (
    RuntimeExecutor
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.runtime_limits import (
    RuntimeLimits
)


class WorkerManager:

    def __init__(
        self,
        kernel: RuntimeKernel,
    ):

        self.kernel = kernel

        self.executor = RuntimeExecutor(
            kernel
        )

        self._workers: Dict[
            str, AgentWorker
        ] = {}

        self._worker_metadata: Dict[
            str, dict
        ] = {}

    # ---------------------------------------------------------
    # REGISTER
    # ---------------------------------------------------------

    def register(
        self,
        worker_name: str,
        callable_fn: Callable,
        heartbeat_interval: int = RuntimeLimits.HEARTBEAT_INTERVAL_SECONDS,
        metadata: Optional[dict] = None,
    ):

        metadata = metadata or {}

        metadata.setdefault(
            "capabilities",
            []
        )

        metadata.setdefault(
            "priority",
            100
        )

        metadata.setdefault(
            "reliability",
            1.0
        )

        metadata.setdefault(
            "average_latency_ms",
            0.0
        )

        metadata.setdefault(
            "average_success_rate",
            1.0
        )

        metadata.setdefault(
            "enabled",
            True
        )

        worker = AgentWorker(
            worker_name=worker_name,
            callable_fn=callable_fn,
            heartbeat_interval=heartbeat_interval,
            metadata=metadata,
        )

        self._workers[worker_name] = worker

        self._worker_metadata[worker_name] = {
            "worker_name": worker_name,
            "registered_at": time.time(),
            "heartbeat_interval": heartbeat_interval,
            "metadata": metadata,
        }

        print(
            "[WorkerManager] "
            f"Registered: {worker_name}"
        )

        return worker

    # ---------------------------------------------------------
    # UNREGISTER
    # ---------------------------------------------------------

    def unregister(
        self,
        worker_name: str,
    ):

        if worker_name not in self._workers:

            return False

        del self._workers[worker_name]

        del self._worker_metadata[worker_name]

        print(
            "[WorkerManager] "
            f"Unregistered: {worker_name}"
        )

        return True

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get_worker(
        self,
        worker_name: str,
    ):

        return self._workers.get(
            worker_name
        )

    # ---------------------------------------------------------
    # EXISTS
    # ---------------------------------------------------------

    def worker_exists(
        self,
        worker_name: str,
    ):

        return worker_name in self._workers

    # ---------------------------------------------------------
    # LIST
    # ---------------------------------------------------------

    def list_workers(self):

        return list(self._workers.keys())

    # ---------------------------------------------------------
    # WORKER INFO
    # ---------------------------------------------------------

    def get_worker_info(
        self,
        worker_name: str,
    ):

        return self._worker_metadata.get(
            worker_name
        )

    # ---------------------------------------------------------
    # ALL WORKER INFO
    # ---------------------------------------------------------

    def list_worker_info(self):

        return [
            dict(info)
            for info in
            self._worker_metadata.values()
        ]

    # ---------------------------------------------------------
    # EXECUTE
    # ---------------------------------------------------------

    def execute(
        self,
        worker_name: str,
        agent_name: Optional[str] = None,
        args: Optional[list] = None,
        kwargs: Optional[dict] = None,
        metadata: Optional[dict] = None,
    ):

        worker = self._workers.get(worker_name)

        if not worker:

            print(
                "[WorkerManager] "
                f"Worker not found: {worker_name}"
            )

            return {
                "success": False,
                "error": (
                    f"Worker not found: "
                    f"{worker_name}"
                ),
                "runtime": None,
                "result": None,
            }

        resolved_agent_name = (
            agent_name or worker_name
        )

        callable_fn = worker.as_callable(
            self.kernel
        )

        result = self.executor.execute(
            resolved_agent_name,
            callable_fn,
            *(args or []),
            **(kwargs or {}),
        )

        return result

    # ---------------------------------------------------------
    # EXECUTE RAW
    # ---------------------------------------------------------

    def execute_raw(
        self,
        worker_name: str,
        runtime,
        args: Optional[list] = None,
        kwargs: Optional[dict] = None,
    ):

        worker = self._workers.get(
            worker_name
        )

        if not worker:

            print(
                "[WorkerManager] "
                f"Worker not found: {worker_name}"
            )

            return None

        return worker.execute(
            runtime,
            self.kernel,
            *(args or []),
            **(kwargs or {}),
        )

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    def status(self):

        return {
            "registered_workers": len(
                self._workers
            ),
            "worker_names": self.list_workers(),
        }

    def find_best_worker(
        self,
        *capabilities: str,
    ):

        from core.capabilities.capability_registry import (
            CapabilityRegistry,
        )

        registry = CapabilityRegistry(self)

        return registry.find_worker(
            *capabilities
        )