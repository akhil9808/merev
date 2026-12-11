from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class RuntimeContext:

    runtime_id: str

    task_name: str

    workspace_path: str

    permissions: dict = field(
        default_factory=dict
    )

    metadata: dict = field(
        default_factory=dict
    )

    memory_scope: Optional[str] = None

    active_tools: list = field(
        default_factory=list
    )

    # ---------------------------------------------------------
    # SERIALIZE
    # ---------------------------------------------------------

    def to_dict(self):

        return {
            "runtime_id": self.runtime_id,
            "task_name": self.task_name,
            "workspace_path": (
                self.workspace_path
            ),
            "permissions": (
                self.permissions
            ),
            "metadata": self.metadata,
            "memory_scope": (
                self.memory_scope
            ),
            "active_tools": (
                self.active_tools
            ),
        }

    # ---------------------------------------------------------
    # REGISTER TOOL
    # ---------------------------------------------------------

    def register_tool(
        self,
        tool_name: str,
    ):

        if tool_name not in (
            self.active_tools
        ):

            self.active_tools.append(
                tool_name
            )

    # ---------------------------------------------------------
    # REMOVE TOOL
    # ---------------------------------------------------------

    def remove_tool(
        self,
        tool_name: str,
    ):

        if tool_name in (
            self.active_tools
        ):

            self.active_tools.remove(
                tool_name
            )

    # ---------------------------------------------------------
    # TOOL EXISTS
    # ---------------------------------------------------------

    def has_tool(
        self,
        tool_name: str,
    ):

        return (
            tool_name
            in self.active_tools
        )