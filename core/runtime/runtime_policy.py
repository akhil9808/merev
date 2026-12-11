from dataclasses import dataclass, field
from typing import Dict, List


# =========================================================
# DEFAULT LIMITS
# =========================================================

DEFAULT_MAX_RUNTIME_SECONDS = 3600

DEFAULT_MAX_MEMORY_MB = 2048

DEFAULT_MAX_CPU_PERCENT = 80

DEFAULT_MAX_FILES = 10000

DEFAULT_MAX_WORKSPACE_SIZE_MB = 512


# =========================================================
# RUNTIME POLICY
# =========================================================

@dataclass
class RuntimePolicy:

    # -----------------------------------------------------
    # IDENTIFICATION
    # -----------------------------------------------------

    policy_name: str

    description: str = ""

    # -----------------------------------------------------
    # EXECUTION LIMITS
    # -----------------------------------------------------

    max_runtime_seconds: int = (
        DEFAULT_MAX_RUNTIME_SECONDS
    )

    max_memory_mb: int = (
        DEFAULT_MAX_MEMORY_MB
    )

    max_cpu_percent: int = (
        DEFAULT_MAX_CPU_PERCENT
    )

    # -----------------------------------------------------
    # WORKSPACE LIMITS
    # -----------------------------------------------------

    max_files: int = (
        DEFAULT_MAX_FILES
    )

    max_workspace_size_mb: int = (
        DEFAULT_MAX_WORKSPACE_SIZE_MB
    )

    # -----------------------------------------------------
    # CAPABILITIES
    # -----------------------------------------------------

    allow_network: bool = False

    allow_shell: bool = False

    allow_file_write: bool = True

    allow_file_delete: bool = False

    allow_memory_write: bool = True

    allow_patch_apply: bool = False

    # -----------------------------------------------------
    # SECURITY
    # -----------------------------------------------------

    allowed_paths: List[str] = field(
        default_factory=list
    )

    blocked_paths: List[str] = field(
        default_factory=list
    )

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
            "policy_name": self.policy_name,
            "description": self.description,
            "max_runtime_seconds": self.max_runtime_seconds,
            "max_memory_mb": self.max_memory_mb,
            "max_cpu_percent": self.max_cpu_percent,
            "max_files": self.max_files,
            "max_workspace_size_mb": self.max_workspace_size_mb,
            "allow_network": self.allow_network,
            "allow_shell": self.allow_shell,
            "allow_file_write": self.allow_file_write,
            "allow_file_delete": self.allow_file_delete,
            "allow_memory_write": self.allow_memory_write,
            "allow_patch_apply": self.allow_patch_apply,
            "allowed_paths": self.allowed_paths,
            "blocked_paths": self.blocked_paths,
            "allowed_extensions": self.allowed_extensions,
            "blocked_extensions": self.blocked_extensions,
            "metadata": self.metadata,
        }

    # =====================================================
    # SUMMARY
    # Alias for to_dict() — used by RuntimeExecutor when
    # embedding policy details in execution result payloads.
    # =====================================================

    def summary(self):

        return self.to_dict()

    # =====================================================
    # DESERIALIZATION
    # =====================================================

    @classmethod
    def from_dict(
        cls,
        data: Dict,
    ):

        return cls(
            policy_name=data.get(
                "policy_name",
                "default"
            ),
            description=data.get(
                "description",
                ""
            ),
            max_runtime_seconds=data.get(
                "max_runtime_seconds",
                DEFAULT_MAX_RUNTIME_SECONDS
            ),
            max_memory_mb=data.get(
                "max_memory_mb",
                DEFAULT_MAX_MEMORY_MB
            ),
            max_cpu_percent=data.get(
                "max_cpu_percent",
                DEFAULT_MAX_CPU_PERCENT
            ),
            max_files=data.get(
                "max_files",
                DEFAULT_MAX_FILES
            ),
            max_workspace_size_mb=data.get(
                "max_workspace_size_mb",
                DEFAULT_MAX_WORKSPACE_SIZE_MB
            ),
            allow_network=data.get(
                "allow_network",
                False
            ),
            allow_shell=data.get(
                "allow_shell",
                False
            ),
            allow_file_write=data.get(
                "allow_file_write",
                True
            ),
            allow_file_delete=data.get(
                "allow_file_delete",
                False
            ),
            allow_memory_write=data.get(
                "allow_memory_write",
                True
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
# DEFAULT POLICIES
# =========================================================

SAFE_READONLY_POLICY = RuntimePolicy(
    policy_name="safe_readonly",

    description=(
        "Read-only runtime policy"
    ),

    allow_network=False,

    allow_shell=False,

    allow_file_write=False,

    allow_file_delete=False,

    allow_patch_apply=False,
)


STANDARD_AGENT_POLICY = RuntimePolicy(
    policy_name="standard_agent",

    description=(
        "Standard local agent policy"
    ),

    allow_network=False,

    allow_shell=False,

    allow_file_write=True,

    allow_file_delete=False,

    allow_patch_apply=True,
)


BROWSER_AGENT_POLICY = RuntimePolicy(
    policy_name="browser_agent",

    description=(
        "Browser automation policy"
    ),

    allow_network=True,

    allow_shell=False,

    allow_file_write=True,

    allow_file_delete=False,

    allow_patch_apply=False,
)
