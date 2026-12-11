import traceback
from typing import Callable, Optional

from core.runtime.agent_runtime import (
    AgentRuntime
)


from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.permission_manager import (
    AgentPermissions,
)


class RuntimeExecutor:

    def __init__(
        self,
        kernel: RuntimeKernel,
    ):

        self.kernel = kernel

        self.agent_runtime = AgentRuntime(
            kernel
        )

    # ---------------------------------------------------------
    # BUILD POLICY
    # ---------------------------------------------------------

    def _build_policy(
        self,
        agent_name: str,
        metadata: Optional[dict] = None,
    ):

        metadata = metadata or {}

        policy_name = metadata.get(
            "policy_name",
            "standard_agent"
        )

        return AgentPermissions(
            agent_name=agent_name,
            allow_network=metadata.get(
                "allow_network",
                False
            ),
            allow_shell=metadata.get(
                "allow_shell",
                False
            ),
            allow_file_write=metadata.get(
                "allow_file_write",
                True
            ),
            allow_file_delete=metadata.get(
                "allow_file_delete",
                False
            ),
            allow_memory_write=metadata.get(
                "allow_memory_write",
                True
            ),
            allow_patch_apply=metadata.get(
                "allow_patch_apply",
                True
            ),
        )

    # ---------------------------------------------------------
    # EXECUTE
    #
    # NOTE: *args must come before the keyword-only metadata
    # parameter so that positional callers (scheduler, worker
    # manager) can still splat task.args without ambiguity.
    # metadata is therefore always passed as a keyword arg.
    # ---------------------------------------------------------

    def execute(
        self,
        agent_name: str,
        target: Callable,
        *args,
        metadata: Optional[dict] = None,
        **kwargs,
    ):

        metadata = metadata or {}

        runtime = (
            self.agent_runtime
            .create_agent_runtime(
                agent_name=agent_name,
                metadata=metadata,
            )
        )

        policy = self._build_policy(
            agent_name,
            metadata
        )


        try:

            self.agent_runtime.start_agent(
                runtime
            )


            # -------------------------------------------------
            # EXECUTE TARGET
            # -------------------------------------------------

            result = target(
                runtime,
                *args,
                **kwargs,
            )

            self.agent_runtime.complete_agent(
                runtime
            )

            return {
                "success": True,
                "runtime": runtime,
                "result": result,
                "policy": policy.to_dict(),
            }

        except Exception as e:

            traceback.print_exc()

            self.agent_runtime.fail_agent(
                runtime,
                str(e)
            )

            return {
                "success": False,
                "runtime": runtime,
                "error": str(e),
                "policy": policy.to_dict(),
            }

    # ---------------------------------------------------------
    # EXECUTE WITH POLICY
    # ---------------------------------------------------------

    def execute_with_policy(
        self,
        agent_name: str,
        target: Callable,
        policy: AgentPermissions,
        *args,
        metadata: Optional[dict] = None,
        **kwargs,
    ):

        metadata = metadata or {}

        metadata.update({
            "policy_name": policy.policy_name,
            "allow_network": policy.allow_network,
            "allow_shell": policy.allow_shell,
            "allow_file_write": policy.allow_file_write,
            "allow_file_delete": policy.allow_file_delete,
            "allow_memory_write": policy.allow_memory_write,
            "allow_patch_apply": policy.allow_patch_apply,
        })

        return self.execute(
            agent_name,
            target,
            *args,
            metadata=metadata,
            **kwargs,
        )
