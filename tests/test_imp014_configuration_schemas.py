"""
Acceptance tests for IMP-014 Step 2A.

These tests establish the canonical typed configuration schema
foundation without changing the existing IMP-013 configuration
access surface.
"""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from config.schemas import (
    ConfigValue,
    ConfigurationValidationError,
    ExecutionConfig,
    MemoryConfig,
    NexoraConfiguration,
    PlannerConfig,
    ProviderConfig,
    RuntimeConfig,
    SecurityConfig,
    SubSystemConfig,
)


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "config" / "schemas.py"


def test_root_configuration_defaults_are_valid():
    configuration = NexoraConfiguration()

    assert configuration.runtime.thread_pool_size == 4
    assert configuration.providers.model_name == "qwen2.5:3b"
    assert configuration.planner.decomposition_limit == 20
    assert configuration.execution.max_retries == 3
    assert configuration.memory.data_dir == Path("data")


def test_configuration_contract_is_immutable():
    configuration = NexoraConfiguration()

    with pytest.raises(FrozenInstanceError):
        configuration.runtime = RuntimeConfig(
            thread_pool_size=8
        )


def test_runtime_thread_pool_rejects_string():
    with pytest.raises(ConfigurationValidationError):
        RuntimeConfig(
            thread_pool_size="8",
        )


def test_runtime_thread_pool_rejects_zero():
    with pytest.raises(ConfigurationValidationError):
        RuntimeConfig(
            thread_pool_size=0,
        )


def test_runtime_timeout_rejects_boolean():
    with pytest.raises(ConfigurationValidationError):
        RuntimeConfig(
            signal_timeout_seconds=True,
        )


def test_provider_model_must_not_be_empty():
    with pytest.raises(ConfigurationValidationError):
        ProviderConfig(
            model_name="   ",
        )


def test_provider_token_limit_rejects_invalid_type():
    with pytest.raises(ConfigurationValidationError):
        ProviderConfig(
            max_tokens="4096",
        )


def test_planner_template_path_requires_path():
    with pytest.raises(ConfigurationValidationError):
        PlannerConfig(
            template_path="prompts",
        )


def test_execution_parallel_flag_requires_bool():
    with pytest.raises(ConfigurationValidationError):
        ExecutionConfig(
            enable_parallel_execution=1,
        )


def test_memory_data_directory_requires_path():
    with pytest.raises(ConfigurationValidationError):
        MemoryConfig(
            data_dir="data",
        )


def test_security_config_rejects_non_tuple_paths():
    with pytest.raises(ConfigurationValidationError):
        SecurityConfig(
            protected_paths=["private"],
        )


def test_security_config_rejects_non_string_tuple_members():
    with pytest.raises(ConfigurationValidationError):
        SecurityConfig(
            cors_domains=("localhost", 123),
        )


def test_config_value_preserves_resolution_source():
    value = ConfigValue(
        key="nexora.runtime.thread_pool_size",
        value=8,
        source="environment",
    )

    assert value.key == (
        "nexora.runtime.thread_pool_size"
    )
    assert value.value == 8
    assert value.source == "environment"
    assert value.secret is False


def test_subsystem_config_exposes_namespaced_values():
    sub_config = SubSystemConfig(
        namespace="nexora.runtime",
        values={
            "thread_pool_size": 8,
            "signal_timeout_seconds": 30.0,
        },
    )

    assert sub_config.namespace == "nexora.runtime"
    assert sub_config.get("thread_pool_size") == 8
    assert sub_config.get("missing", "fallback") == "fallback"


def test_schema_module_has_no_upward_nexora_dependencies():
    source = SCHEMAS.read_text(
        encoding="utf-8-sig"
    )

    tree = ast.parse(
        source,
        filename=str(SCHEMAS),
    )

    forbidden_prefixes = (
        "core",
        "kernel",
        "memory",
        "providers",
        "tools",
        "server",
        "api",
        "capabilities",
    )

    violations = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith(
                    forbidden_prefixes
                ):
                    violations.append(
                        alias.name
                    )

        if isinstance(node, ast.ImportFrom):
            module = node.module or ""

            if module.startswith(
                forbidden_prefixes
            ):
                violations.append(
                    module
                )

    assert not violations, (
        "Configuration schema has forbidden "
        "upward dependencies: "
        + ", ".join(sorted(set(violations)))
    )
