from dataclasses import dataclass, field
from typing import Dict, List


# =========================================================
# AGENT PERMISSIONS
# =========================================================

@dataclass
class AgentPermissions:

    # -----------------------------------------------------
    # IDENTIFICATION
    # -----------------------------------------------------

    agent_name: str

    # Canonical capability for governed tool dispatch.
    allow_tool_execute: bool = False

    # Governed capability for Model Context Protocol (MCP) tool dispatch.
    allow_mcp_execute: bool = False
    allowed_mcp_servers: List[str] = field(
        default_factory=list
    )

    # -----------------------------------------------------
    # CAPABILITIES
    # -----------------------------------------------------

    allow_network: bool = False

    allow_shell: bool = False

    # Dedicated permission for the AIFiles CLI; separate from general shell access.
    allow_aifiles_cli: bool = False

    allow_file_read: bool = True

    allow_file_write: bool = False

    allow_file_delete: bool = False

    allow_memory_read: bool = True

    allow_memory_write: bool = False

    allow_runtime_control: bool = False

    allow_patch_apply: bool = False

    # -----------------------------------------------------
    # PATH RESTRICTIONS
    # -----------------------------------------------------

    allowed_paths: List[str] = field(
        default_factory=list
    )

    blocked_paths: List[str] = field(
        default_factory=list
    )

    # -----------------------------------------------------
    # EXTENSION RULES
    # -----------------------------------------------------

    allowed_extensions: List[str] = field(
        default_factory=list
    )

    blocked_extensions: List[str] = field(
        default_factory=list
    )

    # -----------------------------------------------------
    # METADATA
    # -----------------------------------------------------

    metadata: Dict = field(
        default_factory=dict
    )

    # =====================================================
    # SERIALIZATION
    # =====================================================

    def to_dict(self):

        return {

            "agent_name": self.agent_name,

            "allow_tool_execute": self.allow_tool_execute,
            "allow_mcp_execute": self.allow_mcp_execute,
            "allowed_mcp_servers": self.allowed_mcp_servers,

            "allow_network": self.allow_network,

            "allow_shell": self.allow_shell,
            "allow_aifiles_cli": self.allow_aifiles_cli,

            "allow_file_read": self.allow_file_read,

            "allow_file_write": self.allow_file_write,

            "allow_file_delete": self.allow_file_delete,

            "allow_memory_read": self.allow_memory_read,

            "allow_memory_write": self.allow_memory_write,

            "allow_runtime_control": self.allow_runtime_control,

            "allow_patch_apply": self.allow_patch_apply,

            "allowed_paths": self.allowed_paths,

            "blocked_paths": self.blocked_paths,

            "allowed_extensions": self.allowed_extensions,

            "blocked_extensions": self.blocked_extensions,

            "metadata": self.metadata,
        }

    # =====================================================
    # DESERIALIZATION
    # =====================================================

    @classmethod
    def from_dict(
        cls,
        data: Dict,
    ):

        return cls(

            agent_name=data.get(
                "agent_name",
                "unknown_agent"
            ),

            allow_tool_execute=data.get(
                "allow_tool_execute",
                False
            ),

            allow_mcp_execute=data.get(
                "allow_mcp_execute",
                False
            ),

            allowed_mcp_servers=data.get(
                "allowed_mcp_servers",
                []
            ),

            allow_network=data.get(
                "allow_network",
                False
            ),

            allow_shell=data.get(
                "allow_shell",
                False
            ),

            allow_aifiles_cli=data.get(
                "allow_aifiles_cli",
                False
            ),

            allow_file_read=data.get(
                "allow_file_read",
                True
            ),

            allow_file_write=data.get(
                "allow_file_write",
                False
            ),

            allow_file_delete=data.get(
                "allow_file_delete",
                False
            ),

            allow_memory_read=data.get(
                "allow_memory_read",
                True
            ),

            allow_memory_write=data.get(
                "allow_memory_write",
                False
            ),

            allow_runtime_control=data.get(
                "allow_runtime_control",
                False
            ),

            allow_patch_apply=data.get(
                "allow_patch_apply",
                False
            ),

            allowed_paths=data.get(
                "allowed_paths",
                []
            ),

            blocked_paths=data.get(
                "blocked_paths",
                []
            ),

            allowed_extensions=data.get(
                "allowed_extensions",
                []
            ),

            blocked_extensions=data.get(
                "blocked_extensions",
                []
            ),

            metadata=data.get(
                "metadata",
                {}
            ),
        )


# =========================================================
# PERMISSION MANAGER
# =========================================================

class PermissionManager:

    def __init__(self):

        self._permissions = {}

    # =====================================================
    # REGISTER
    # =====================================================

    def register_permissions(
        self,
        permissions: AgentPermissions,
    ):

        self._permissions[
            permissions.agent_name
        ] = permissions

    # =====================================================
    # GET
    # =====================================================

    def get_permissions(
        self,
        agent_name: str,
    ):

        return self._permissions.get(
            agent_name
        )

    # =====================================================
    # EXISTS
    # =====================================================

    def has_permissions(
        self,
        agent_name: str,
    ):

        return (
            agent_name
            in self._permissions
        )

    # =====================================================
    # REMOVE
    # =====================================================

    def remove_permissions(
        self,
        agent_name: str,
    ):

        if (
            agent_name
            in self._permissions
        ):

            del self._permissions[
                agent_name
            ]

            return True

        return False

    # =====================================================
    # VALIDATE CAPABILITY
    # =====================================================

    def validate_capability(
        self,
        agent_name: str,
        capability: str,
    ):

        permissions = self.get_permissions(
            agent_name
        )

        if permissions is None:

            return False

        capability_map = {
            "network": "allow_network",
            "shell": "allow_shell",
            "aifiles_cli": "allow_aifiles_cli",
            "file_read": "allow_file_read",
            "file_write": "allow_file_write",
            "file_delete": "allow_file_delete",
            "memory_read": "allow_memory_read",
            "memory_write": "allow_memory_write",
            "runtime_control": "allow_runtime_control",
            "patch_apply": "allow_patch_apply",
            "tool_execute": "allow_tool_execute",
            "mcp_execute": "allow_mcp_execute",
        }

        permission_field = capability_map.get(
            capability,
            capability,
        )

        return bool(
            getattr(
                permissions,
                permission_field,
                False
            )
        )

    # =====================================================
    # VALIDATE MCP SERVER
    # =====================================================

    def validate_mcp_server(
        self,
        agent_name: str,
        server_id: str,
    ) -> bool:
        permissions = self.get_permissions(agent_name)
        if permissions is None:
            return False
        if not getattr(permissions, "allow_mcp_execute", False):
            return False
        clean_sid = str(server_id).strip().lower()
        allowed = [
            str(s).strip().lower()
            for s in getattr(permissions, "allowed_mcp_servers", [])
        ]
        return "*" in allowed or clean_sid in allowed

    # =====================================================
    # LIST
    # =====================================================

    def list_agents(self):

        return sorted(
            self._permissions.keys()
        )

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        return {

            agent: perms.to_dict()

            for agent, perms in (
                self._permissions.items()
            )
        }


# =========================================================
# DEFAULT PERMISSIONS
# =========================================================

READONLY_AGENT = AgentPermissions(

    agent_name="readonly_agent",

    allow_file_read=True,

    allow_file_write=False,

    allow_file_delete=False,

    allow_network=False,

    allow_shell=False,
)


BROWSER_AGENT = AgentPermissions(

    agent_name="browser_agent",

    allow_network=True,

    allow_file_read=True,

    allow_file_write=True,

    allow_file_delete=False,

    allow_shell=False,
)


MEMORY_AGENT = AgentPermissions(

    agent_name="memory_agent",

    allow_memory_read=True,

    allow_memory_write=True,

    allow_file_read=True,

    allow_file_write=False,
)


CODE_AGENT = AgentPermissions(

    agent_name="code_agent",

    allow_file_read=True,

    allow_file_write=True,

    allow_patch_apply=True,

    allow_runtime_control=False,
)
