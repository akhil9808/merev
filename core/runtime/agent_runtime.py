import time
from typing import Optional

from core.runtime.task_runtime import (
    TaskRuntime
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)


class AgentRuntime:

    def __init__(
        self,
        kernel: RuntimeKernel,
    ):

        self.kernel = kernel

    # ---------------------------------------------------------
    # CREATE AGENT
    # ---------------------------------------------------------

    def create_agent_runtime(
        self,
        agent_name: str,
        metadata: Optional[dict] = None,
    ):

        runtime = self.kernel.create_runtime(
            task_name=agent_name,
            metadata=metadata or {},
        )

        return runtime

    # ---------------------------------------------------------
    # START
    # ---------------------------------------------------------

    def start_agent(
        self,
        runtime: TaskRuntime,
    ):

        self.kernel.start_runtime(runtime)

        return runtime

    # ---------------------------------------------------------
    # HEARTBEAT
    # ---------------------------------------------------------

    def heartbeat(
        self,
        runtime: TaskRuntime,
    ):

        runtime.last_heartbeat = time.time()

        self.kernel.runtime_manager.update_runtime(
            runtime
        )

        return runtime

    # ---------------------------------------------------------
    # COMPLETE
    # ---------------------------------------------------------

    def complete_agent(
        self,
        runtime: TaskRuntime,
    ):

        self.kernel.complete_runtime(
            runtime
        )

        return runtime

    # ---------------------------------------------------------
    # FAIL
    # ---------------------------------------------------------

    def fail_agent(
        self,
        runtime: TaskRuntime,
        error_message: str,
    ):

        self.kernel.fail_runtime(
            runtime,
            error_message
        )

        return runtime