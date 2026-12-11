import uuid

from core.runtime.runtime_registry import (
    RuntimeRegistry
)

from core.runtime.task_runtime import (
    TaskRuntime
)

from core.runtime.workspace_manager import (
    WorkspaceManager
)


class RuntimeManager:

    def __init__(
        self,
        registry: RuntimeRegistry = None,
    ):

        self._registry = (
            registry
            if registry is not None
            else RuntimeRegistry()
        )

        self._workspace_manager = (
            WorkspaceManager()
        )

    # ---------------------------------------------------------
    # CREATE
    # ---------------------------------------------------------

    def create_runtime(
        self,
        task_name: str,
        metadata=None,
    ):

        runtime_id = (
            f"{task_name}_"
            f"{uuid.uuid4().hex[:8]}"
        )

        workspace = (
            self._workspace_manager
            .create_workspace(
                task_name=task_name,
                task_id=runtime_id,
            )
        )

        runtime = TaskRuntime(
            task_id=runtime_id,
            task_name=task_name,
            workspace_path=workspace[
                "workspace_path"
            ],
            metadata=metadata or {},
        )

        self._registry.register_runtime(
            runtime
        )

        return runtime

    # ---------------------------------------------------------
    # UPDATE
    # ---------------------------------------------------------

    def update_runtime(
        self,
        runtime: TaskRuntime,
    ):

        self._registry.update_runtime(
            runtime
        )

    # ---------------------------------------------------------
    # REMOVE
    # ---------------------------------------------------------

    def remove_runtime(
        self,
        task_id: str,
    ):

        runtime = (
            self._registry.get_runtime(
                task_id
            )
        )

        if runtime:

            self._workspace_manager.delete_workspace(
                task_id
            )

        return self._registry.remove_runtime(
            task_id
        )

    # ---------------------------------------------------------
    # GET
    # ---------------------------------------------------------

    def get_runtime(
        self,
        task_id: str,
    ):

        return self._registry.get_runtime(
            task_id
        )

    # ---------------------------------------------------------
    # ACTIVE
    # ---------------------------------------------------------

    def list_active_runtimes(self):

        runtimes = []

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

            if runtime.status in [
                "created",
                "running",
            ]:

                runtimes.append(
                    runtime.to_dict()
                )

        return runtimes

    # ---------------------------------------------------------
    # ALL
    # ---------------------------------------------------------

    def list_all_runtimes(self):

        runtimes = []

        for task_id in (
            self._registry.list_runtimes()
        ):

            runtime = (
                self._registry.get_runtime(
                    task_id
                )
            )

            if runtime:

                runtimes.append(
                    runtime.to_dict()
                )

        return runtimes