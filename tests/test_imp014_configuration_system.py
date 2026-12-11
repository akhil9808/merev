import os
from pathlib import Path

import pytest

from config.manager import (
    ConfigurationError,
    ConfigurationSystem,
)


def _write(path: Path, content: str) -> None:
    path.write_text(
        content,
        encoding="utf-8",
    )


def _manager(
    tmp_path: Path,
    *,
    built_ins=None,
):
    return ConfigurationSystem(
        profiles_dir=tmp_path,
        built_in_constants=built_ins or {},
    )


def test_configuration_system_exposes_exact_required_public_methods():
    public_methods = {
        name
        for name, value in ConfigurationSystem.__dict__.items()
        if callable(value)
        and not name.startswith("_")
    }

    assert public_methods == {
        "load_configuration",
        "get_value",
        "get_sub_config",
        "reload_configuration",
    }


def test_built_in_constants_are_lowest_precedence(tmp_path):
    manager = _manager(
        tmp_path,
        built_ins={
            "nexora": {
                "runtime": {
                    "thread_pool_size": 2,
                }
            }
        },
    )

    manager.load_configuration(
        "dev",
        {},
    )

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 2
    )


def test_defaults_override_built_in_constants(tmp_path):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    manager = _manager(
        tmp_path,
        built_ins={
            "nexora": {
                "runtime": {
                    "thread_pool_size": 2,
                }
            }
        },
    )

    manager.load_configuration(
        "dev",
        {},
    )

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 4
    )


def test_profile_overrides_defaults(tmp_path):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    _write(
        tmp_path / "dev.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 6
""",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {},
    )

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 6
    )


def test_environment_overrides_profile(
    tmp_path,
    monkeypatch,
):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    _write(
        tmp_path / "dev.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 6
""",
    )

    monkeypatch.setenv(
        "NEXORA_NEXORA__RUNTIME__THREAD_POOL_SIZE",
        "8",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {},
    )

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 8
    )

    assert isinstance(
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        ),
        int,
    )


def test_cli_overrides_environment_variables(
    tmp_path,
    monkeypatch,
):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    _write(
        tmp_path / "dev.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 6
""",
    )

    monkeypatch.setenv(
        "NEXORA_NEXORA__RUNTIME__THREAD_POOL_SIZE",
        "8",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {
            "nexora": {
                "runtime": {
                    "thread_pool_size": 10,
                }
            }
        },
    )

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 10
    )


def test_full_precedence_order(
    tmp_path,
    monkeypatch,
):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    _write(
        tmp_path / "dev.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 6
""",
    )

    monkeypatch.setenv(
        "NEXORA_NEXORA__RUNTIME__THREAD_POOL_SIZE",
        "8",
    )

    manager = _manager(
        tmp_path,
        built_ins={
            "nexora": {
                "runtime": {
                    "thread_pool_size": 2,
                }
            }
        },
    )

    manager.load_configuration(
        "development",
        {
            "nexora": {
                "runtime": {
                    "thread_pool_size": 10,
                }
            }
        },
    )

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 10
    )


def test_environment_boolean_casting(
    tmp_path,
    monkeypatch,
):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  execution:
    enable_parallel_execution: false
""",
    )

    monkeypatch.setenv(
        "NEXORA_NEXORA__EXECUTION__ENABLE_PARALLEL_EXECUTION",
        "true",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "test",
        {},
    )

    value = manager.get_value(
        "nexora.execution.enable_parallel_execution"
    )

    assert value is True


def test_get_sub_config_supports_short_subsystem_name(
    tmp_path,
):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 4
    signal_timeout: 30
""",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {},
    )

    assert manager.get_sub_config(
        "runtime"
    ) == {
        "thread_pool_size": 4,
        "signal_timeout": 30,
    }


def test_get_sub_config_returns_copy(
    tmp_path,
):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {},
    )

    sub_config = manager.get_sub_config(
        "runtime"
    )

    sub_config[
        "thread_pool_size"
    ] = 999

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 4
    )


def test_reload_re_reads_profile_without_restart(
    tmp_path,
):
    profile = tmp_path / "dev.yaml"

    _write(
        profile,
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {},
    )

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 4
    )

    _write(
        profile,
        """
nexora:
  runtime:
    thread_pool_size: 12
""",
    )

    assert manager.reload_configuration() is True

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 12
    )


def test_reload_retains_explicit_overrides(
    tmp_path,
):
    profile = tmp_path / "dev.yaml"

    _write(
        profile,
        """
nexora:
  runtime:
    thread_pool_size: 4
""",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {
            "nexora": {
                "runtime": {
                    "thread_pool_size": 20,
                }
            }
        },
    )

    _write(
        profile,
        """
nexora:
  runtime:
    thread_pool_size: 12
""",
    )

    manager.reload_configuration()

    assert (
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )
        == 20
    )


def test_configuration_manager_never_writes_profile_files(
    tmp_path,
):
    profile = tmp_path / "dev.yaml"

    original = """
nexora:
  runtime:
    thread_pool_size: 4
"""

    _write(
        profile,
        original,
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {
            "nexora": {
                "runtime": {
                    "thread_pool_size": 99,
                }
            }
        },
    )

    assert profile.read_text(
        encoding="utf-8"
    ) == original


def test_secret_like_values_are_rejected_from_profile_files(
    tmp_path,
):
    _write(
        tmp_path / "dev.yaml",
        """
nexora:
  security:
    api_key: raw-secret
""",
    )

    manager = _manager(tmp_path)

    with pytest.raises(
        ConfigurationError
    ):
        manager.load_configuration(
            "dev",
            {},
        )


def test_secret_can_enter_through_environment(
    tmp_path,
    monkeypatch,
):
    _write(
        tmp_path / "defaults.yaml",
        """
nexora:
  security:
    cors_domains: localhost
""",
    )

    monkeypatch.setenv(
        "NEXORA_NEXORA__SECURITY__API_KEY",
        "environment-secret",
    )

    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {},
    )

    assert (
        manager.get_value(
            "nexora.security.api_key"
        )
        == "environment-secret"
    )


def test_unknown_key_raises_key_error(
    tmp_path,
):
    manager = _manager(tmp_path)

    manager.load_configuration(
        "dev",
        {},
    )

    with pytest.raises(KeyError):
        manager.get_value(
            "nexora.unknown.value"
        )


def test_access_before_load_fails(
    tmp_path,
):
    manager = _manager(tmp_path)

    with pytest.raises(
        ConfigurationError
    ):
        manager.get_value(
            "nexora.runtime.thread_pool_size"
        )


def test_invalid_profile_name_fails(
    tmp_path,
):
    manager = _manager(tmp_path)

    with pytest.raises(
        ConfigurationError
    ):
        manager.load_configuration(
            "invalid-profile",
            {},
        )


def test_manager_contains_no_profile_write_operations():
    source = Path(
        "config/manager.py"
    ).read_text(
        encoding="utf-8"
    )

    assert ".write_text(" not in source
    assert ".write_bytes(" not in source
    assert "yaml.safe_dump" not in source
    assert "yaml.dump" not in source