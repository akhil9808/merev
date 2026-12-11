"""Compatibility re-export for MEREV SharedWorkspace / Blackboard."""

from core.blackboard.workspace import (
    Blackboard,
    SharedWorkspace,
    WorkspaceTaskState,
    get_shared_workspace,
)

__all__ = [
    "Blackboard",
    "SharedWorkspace",
    "WorkspaceTaskState",
    "get_shared_workspace",
]
