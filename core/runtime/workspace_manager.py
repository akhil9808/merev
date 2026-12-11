import os
import shutil

from core.runtime.workspace_guard import (
    WorkspaceGuard
)

from core.runtime.runtime_limits import (
    RuntimeLimits
)


# Default root under which all task workspaces are created.

_WORKSPACES_ROOT = os.path.join(
    "data",
    "workspaces",
)


class WorkspaceManager:

    def __init__(
        self,
        workspaces_root: str = _WORKSPACES_ROOT,
    ):

        self.workspaces_root = os.path.abspath(
            workspaces_root
        )

        os.makedirs(
            self.workspaces_root,
            exist_ok=True
        )

    # ---------------------------------------------------------
    # WORKSPACE PATH
    # ---------------------------------------------------------

    def _workspace_path(
        self,
        task_id: str,
    ):

        return os.path.join(
            self.workspaces_root,
            task_id,
        )

    # ---------------------------------------------------------
    # CREATE WORKSPACE
    # ---------------------------------------------------------

    def create_workspace(
        self,
        task_name: str,
        task_id: str,
    ):

        workspace_path = self._workspace_path(
            task_id
        )

        os.makedirs(
            workspace_path,
            exist_ok=True
        )

        print(
            "[WorkspaceManager] "
            f"Created workspace: {workspace_path}"
        )

        return {
            "task_id": task_id,
            "task_name": task_name,
            "workspace_path": workspace_path,
        }

    # ---------------------------------------------------------
    # DELETE WORKSPACE
    # ---------------------------------------------------------

    def delete_workspace(
        self,
        task_id: str,
    ):

        workspace_path = self._workspace_path(
            task_id
        )

        if not os.path.exists(workspace_path):

            return False

        try:

            shutil.rmtree(workspace_path)

            print(
                "[WorkspaceManager] "
                f"Deleted workspace: {workspace_path}"
            )

            return True

        except Exception as e:

            print(
                "[WorkspaceManager] "
                f"Delete failed for {task_id}: {e}"
            )

            return False

    # ---------------------------------------------------------
    # EXISTS
    # ---------------------------------------------------------

    def workspace_exists(
        self,
        task_id: str,
    ):

        return os.path.isdir(
            self._workspace_path(task_id)
        )

    # ---------------------------------------------------------
    # SIZE
    # ---------------------------------------------------------

    def workspace_size_bytes(
        self,
        task_id: str,
    ):

        workspace_path = self._workspace_path(
            task_id
        )

        if not os.path.exists(workspace_path):

            return 0

        guard = WorkspaceGuard(
            workspace_root=workspace_path
        )

        return guard.workspace_size_bytes()

    # ---------------------------------------------------------
    # FILE COUNT
    # ---------------------------------------------------------

    def workspace_file_count(
        self,
        task_id: str,
    ):

        workspace_path = self._workspace_path(
            task_id
        )

        if not os.path.exists(workspace_path):

            return 0

        guard = WorkspaceGuard(
            workspace_root=workspace_path
        )

        return guard.file_count()

    # ---------------------------------------------------------
    # GUARD FOR TASK
    # Returns a WorkspaceGuard scoped to the task's workspace.
    # ---------------------------------------------------------

    def get_guard(
        self,
        task_id: str,
    ):

        workspace_path = self._workspace_path(
            task_id
        )

        return WorkspaceGuard(
            workspace_root=workspace_path
        )

    # ---------------------------------------------------------
    # LIST ALL WORKSPACES
    # ---------------------------------------------------------

    def list_workspaces(self):

        if not os.path.exists(
            self.workspaces_root
        ):

            return []

        return [
            entry
            for entry in os.listdir(
                self.workspaces_root
            )
            if os.path.isdir(
                os.path.join(
                    self.workspaces_root,
                    entry,
                )
            )
        ]

    # ---------------------------------------------------------
    # VALIDATE SIZE LIMIT
    # ---------------------------------------------------------

    def validate_size_limit(
        self,
        task_id: str,
    ):

        size = self.workspace_size_bytes(
            task_id
        )

        if size > RuntimeLimits.MAX_WORKSPACE_SIZE_BYTES:

            raise RuntimeError(
                "[WorkspaceManager] "
                f"Workspace size limit exceeded "
                f"for {task_id}: {size} bytes"
            )

        return size

    # ---------------------------------------------------------
    # VALIDATE FILE COUNT LIMIT
    # ---------------------------------------------------------

    def validate_file_count_limit(
        self,
        task_id: str,
    ):

        count = self.workspace_file_count(
            task_id
        )

        if count > RuntimeLimits.MAX_WORKSPACE_FILES:

            raise RuntimeError(
                "[WorkspaceManager] "
                f"File count limit exceeded "
                f"for {task_id}: {count} files"
            )

        return count
