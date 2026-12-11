"""
IMP-013 canonical configuration foundation acceptance tests.
"""

from dataclasses import FrozenInstanceError
from pathlib import Path
import os

from config.settings import (
    DEFAULT_DATA_DIR,
    DEFAULT_LOG_FILENAME,
    DEFAULT_MEMORY_FILENAME,
    DEFAULT_MODEL_NAME,
    DEFAULT_SYSTEM_PROMPT_PATH,
    NexoraSettings,
    get_data_dir,
    get_github_token,
    get_log_path,
    get_memory_path,
    get_model_name,
    get_settings,
    get_system_prompt_path,
)


def _reset_settings():
    get_settings.cache_clear()


def test_settings_contract_is_immutable():
    settings = NexoraSettings(
        model_name="model",
        data_dir=Path("data"),
        system_prompt_path=Path("prompts/system_prompt.txt"),
        memory_path=Path("data/memory.json"),
        log_path=Path("data/conversation_logs.json"),
        github_token=None,
    )

    try:
        settings.model_name = "changed"
    except FrozenInstanceError:
        pass
    else:
        raise AssertionError(
            "NexoraSettings must be immutable."
        )


def test_default_configuration_matches_legacy_contract():
    old_data_dir = os.environ.pop(
        "NEXORA_DATA_DIR",
        None,
    )

    try:
        _reset_settings()

        settings = get_settings()

        assert settings.model_name == DEFAULT_MODEL_NAME
        assert settings.model_name == "qwen2.5:3b"

        assert settings.data_dir == Path(
            DEFAULT_DATA_DIR
        )

        assert settings.system_prompt_path == Path(
            DEFAULT_SYSTEM_PROMPT_PATH
        )

        assert settings.memory_path == (
            Path(DEFAULT_DATA_DIR)
            / DEFAULT_MEMORY_FILENAME
        )

        assert settings.log_path == (
            Path(DEFAULT_DATA_DIR)
            / DEFAULT_LOG_FILENAME
        )

    finally:
        if old_data_dir is not None:
            os.environ[
                "NEXORA_DATA_DIR"
            ] = old_data_dir

        _reset_settings()


def test_data_directory_environment_override():
    old_value = os.environ.get(
        "NEXORA_DATA_DIR"
    )

    try:
        os.environ[
            "NEXORA_DATA_DIR"
        ] = "custom_data"

        _reset_settings()

        assert get_data_dir() == Path(
            "custom_data"
        )

        assert get_memory_path() == Path(
            "custom_data/memory.json"
        )

        assert get_log_path() == Path(
            "custom_data/conversation_logs.json"
        )

    finally:
        if old_value is None:
            os.environ.pop(
                "NEXORA_DATA_DIR",
                None,
            )
        else:
            os.environ[
                "NEXORA_DATA_DIR"
            ] = old_value

        _reset_settings()


def test_optional_github_secret_is_normalized():
    old_value = os.environ.get(
        "GITHUB_TOKEN"
    )

    try:
        os.environ[
            "GITHUB_TOKEN"
        ] = "   "

        _reset_settings()

        assert get_github_token() is None

        os.environ[
            "GITHUB_TOKEN"
        ] = "test-token"

        _reset_settings()

        assert get_github_token() == (
            "test-token"
        )

    finally:
        if old_value is None:
            os.environ.pop(
                "GITHUB_TOKEN",
                None,
            )
        else:
            os.environ[
                "GITHUB_TOKEN"
            ] = old_value

        _reset_settings()


def test_public_accessors_return_canonical_values():
    _reset_settings()

    settings = get_settings()

    assert get_model_name() == (
        settings.model_name
    )

    assert get_data_dir() == (
        settings.data_dir
    )

    assert get_system_prompt_path() == (
        settings.system_prompt_path
    )

    assert get_memory_path() == (
        settings.memory_path
    )

    assert get_log_path() == (
        settings.log_path
    )


def test_settings_snapshot_is_cached():
    _reset_settings()

    first = get_settings()
    second = get_settings()

    assert first is second


def run():
    tests = [
        test_settings_contract_is_immutable,
        test_default_configuration_matches_legacy_contract,
        test_data_directory_environment_override,
        test_optional_github_secret_is_normalized,
        test_public_accessors_return_canonical_values,
        test_settings_snapshot_is_cached,
    ]

    for test in tests:
        test()
        print(
            f"PASS: {test.__name__}"
        )

    print(
        "\nIMP-013 config foundation tests "
        f"passed: {len(tests)}/{len(tests)}"
    )


if __name__ == "__main__":
    run()
