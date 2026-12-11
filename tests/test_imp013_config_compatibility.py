"""
IMP-013 legacy configuration compatibility acceptance tests.
"""

from pathlib import Path

import core.config as legacy_config

from config import (
    get_log_path,
    get_memory_path,
    get_model_name,
    get_system_prompt_path,
)


def test_legacy_model_name_matches_canonical_config():
    assert legacy_config.MODEL_NAME == (
        get_model_name()
    )


def test_legacy_system_prompt_path_matches_canonical_config():
    assert legacy_config.SYSTEM_PROMPT_PATH == get_system_prompt_path().as_posix()


def test_legacy_memory_path_matches_canonical_config():
    assert legacy_config.MEMORY_PATH == get_memory_path().as_posix()


def test_legacy_log_path_matches_canonical_config():
    assert legacy_config.LOG_PATH == get_log_path().as_posix()


def test_legacy_path_contract_remains_string_based():
    assert isinstance(
        legacy_config.SYSTEM_PROMPT_PATH,
        str,
    )

    assert isinstance(
        legacy_config.MEMORY_PATH,
        str,
    )

    assert isinstance(
        legacy_config.LOG_PATH,
        str,
    )

    assert isinstance(
        get_system_prompt_path(),
        Path,
    )


def test_legacy_core_config_model_name_remains_importable():
    from core.config import MODEL_NAME

    assert isinstance(MODEL_NAME, str)
    assert MODEL_NAME

def run():
    tests = [
        test_legacy_model_name_matches_canonical_config,
        test_legacy_system_prompt_path_matches_canonical_config,
        test_legacy_memory_path_matches_canonical_config,
        test_legacy_log_path_matches_canonical_config,
        test_legacy_path_contract_remains_string_based,
        test_existing_legacy_consumers_import,
    ]

    for test in tests:
        test()
        print(
            f"PASS: {test.__name__}"
        )

    print(
        "\nIMP-013 config compatibility tests "
        f"passed: {len(tests)}/{len(tests)}"
    )


if __name__ == "__main__":
    run()
