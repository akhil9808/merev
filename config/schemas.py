"""
Canonical configuration schemas for Nexora.

IMP-014 establishes typed configuration contracts independently from
configuration loading and precedence resolution.

This module is intentionally dependency-light. It uses only Python
standard-library modules and must not import runtime, kernel, memory,
provider, tool, server, or other higher-tier Nexora subsystems.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


class ConfigurationValidationError(ValueError):
    """
    Raised when a configuration value violates its declared schema.
    """


# =========================================================
# VALIDATION HELPERS
#
# These helpers must be defined before schema instances are
# created at module import time.
# =========================================================


def _require_string(
    key: str,
    value: Any,
) -> None:
    if not isinstance(value, str):
        raise ConfigurationValidationError(
            f"{key} must be a string; "
            f"received {type(value).__name__}."
        )


def _require_non_empty_string(
    key: str,
    value: Any,
) -> None:
    _require_string(key, value)

    if not value.strip():
        raise ConfigurationValidationError(
            f"{key} must not be empty."
        )


def _require_bool(
    key: str,
    value: Any,
) -> None:
    if not isinstance(value, bool):
        raise ConfigurationValidationError(
            f"{key} must be a bool; "
            f"received {type(value).__name__}."
        )


def _require_path(
    key: str,
    value: Any,
) -> None:
    if not isinstance(value, Path):
        raise ConfigurationValidationError(
            f"{key} must be pathlib.Path; "
            f"received {type(value).__name__}."
        )


def _require_int_range(
    key: str,
    value: Any,
    *,
    minimum: int,
    maximum: int,
) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationValidationError(
            f"{key} must be an int; "
            f"received {type(value).__name__}."
        )

    if value < minimum or value > maximum:
        raise ConfigurationValidationError(
            f"{key} must be between "
            f"{minimum} and {maximum}; "
            f"received {value}."
        )


def _require_float_range(
    key: str,
    value: Any,
    *,
    minimum: float,
    maximum: float,
) -> None:
    if isinstance(value, bool) or not isinstance(
        value,
        (int, float),
    ):
        raise ConfigurationValidationError(
            f"{key} must be numeric; "
            f"received {type(value).__name__}."
        )

    numeric_value = float(value)

    if numeric_value < minimum or numeric_value > maximum:
        raise ConfigurationValidationError(
            f"{key} must be between "
            f"{minimum} and {maximum}; "
            f"received {value}."
        )


def _require_string_tuple(
    key: str,
    value: Any,
) -> None:
    if not isinstance(value, tuple):
        raise ConfigurationValidationError(
            f"{key} must be a tuple of strings."
        )

    if any(not isinstance(item, str) for item in value):
        raise ConfigurationValidationError(
            f"{key} must contain only strings."
        )


# =========================================================
# GENERIC CONFIGURATION CONTRACTS
# =========================================================


@dataclass(frozen=True)
class ConfigValue:
    """
    Immutable representation of a resolved configuration value.
    """

    key: str
    value: Any
    source: str
    secret: bool = False


@dataclass(frozen=True)
class SubSystemConfig:
    """
    Immutable configuration view for a subsystem namespace.
    """

    namespace: str
    values: Mapping[str, Any]

    def get(
        self,
        key: str,
        default: Any = None,
    ) -> Any:
        """
        Return a value from the subsystem configuration.
        """

        return self.values.get(
            key,
            default,
        )


# =========================================================
# SUBSYSTEM SCHEMAS
# =========================================================


@dataclass(frozen=True)
class RuntimeConfig:
    """
    Runtime process configuration.
    """

    thread_pool_size: int = 4
    signal_timeout_seconds: float = 30.0

    def __post_init__(self) -> None:
        _require_int_range(
            "nexora.runtime.thread_pool_size",
            self.thread_pool_size,
            minimum=1,
            maximum=256,
        )

        _require_float_range(
            "nexora.runtime.signal_timeout_seconds",
            self.signal_timeout_seconds,
            minimum=0.1,
            maximum=3600.0,
        )


@dataclass(frozen=True)
class ProviderConfig:
    """
    Provider and LLM client configuration.

    Secrets are intentionally excluded from this schema.
    Credentials belong to the external environment boundary.
    """

    model_name: str = "qwen2.5:3b"
    base_url: str = ""
    timeout_seconds: float = 30.0
    max_tokens: int = 4096

    def __post_init__(self) -> None:
        _require_non_empty_string(
            "nexora.providers.model_name",
            self.model_name,
        )

        _require_string(
            "nexora.providers.base_url",
            self.base_url,
        )

        _require_float_range(
            "nexora.providers.timeout_seconds",
            self.timeout_seconds,
            minimum=0.1,
            maximum=3600.0,
        )

        _require_int_range(
            "nexora.providers.max_tokens",
            self.max_tokens,
            minimum=1,
            maximum=10_000_000,
        )


@dataclass(frozen=True)
class PlannerConfig:
    """
    Planner configuration.
    """

    decomposition_limit: int = 20
    template_path: Path = Path("prompts")
    graph_validation_enabled: bool = True

    def __post_init__(self) -> None:
        _require_int_range(
            "nexora.planner.decomposition_limit",
            self.decomposition_limit,
            minimum=1,
            maximum=10_000,
        )

        _require_path(
            "nexora.planner.template_path",
            self.template_path,
        )

        _require_bool(
            "nexora.planner.graph_validation_enabled",
            self.graph_validation_enabled,
        )


@dataclass(frozen=True)
class ExecutionConfig:
    """
    Execution configuration.
    """

    enable_parallel_execution: bool = False
    max_retries: int = 3
    retry_delay_seconds: float = 1.0

    def __post_init__(self) -> None:
        _require_bool(
            "nexora.execution.enable_parallel_execution",
            self.enable_parallel_execution,
        )

        _require_int_range(
            "nexora.execution.max_retries",
            self.max_retries,
            minimum=0,
            maximum=100,
        )


@dataclass(frozen=True)
class MemoryConfig:
    """
    Memory storage configuration.
    """

    data_dir: Path = Path("data")
    vector_collection_name: str = "nexora_memory"
    text_embedding_model: str = "all-MiniLM-L6-v2"
    image_embedding_model: str = "clip-ViT-B-32"
    chunk_size_chars: int = 1000
    chunk_overlap_chars: int = 100
    min_ocr_text_len: int = 30
    relationship_similarity_threshold: float = 0.75
    relationship_temporal_window_days: int = 7
    relationship_entity_overlap_threshold: float = 0.5
    chroma_fetch_limit: int = 100

    def __post_init__(self) -> None:
        _require_path(
            "nexora.memory.data_dir",
            self.data_dir,
        )

        _require_non_empty_string(
            "nexora.memory.vector_collection_name",
            self.vector_collection_name,
        )


@dataclass(frozen=True)
class SecurityConfig:
    """
    Non-secret security configuration.

    Secret keys and private tokens are deliberately not represented
    here. They must remain environment-injected values.
    """

    protected_paths: tuple[str, ...] = ()
    cors_domains: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_string_tuple(
            "nexora.security.protected_paths",
            self.protected_paths,
        )

        _require_string_tuple(
            "nexora.security.cors_domains",
            self.cors_domains,
        )


# =========================================================
# ROOT CONFIGURATION
#
# Defined after all validators and subsystem schemas so that
# default instance construction is safe during module import.
# =========================================================


@dataclass(frozen=True)
class NexoraConfiguration:
    """
    Immutable root configuration schema.
    """

    runtime: RuntimeConfig = RuntimeConfig()
    providers: ProviderConfig = ProviderConfig()
    planner: PlannerConfig = PlannerConfig()
    execution: ExecutionConfig = ExecutionConfig()
    memory: MemoryConfig = MemoryConfig()
    security: SecurityConfig = SecurityConfig()


__all__ = [
    "ConfigurationValidationError",
    "ConfigValue",
    "SubSystemConfig",
    "RuntimeConfig",
    "ProviderConfig",
    "PlannerConfig",
    "ExecutionConfig",
    "MemoryConfig",
    "SecurityConfig",
    "NexoraConfiguration",
]
