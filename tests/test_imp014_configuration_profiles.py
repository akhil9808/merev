from __future__ import annotations

import ast
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = ROOT / "config" / "profiles"

REQUIRED_PROFILES = (
    "defaults.yaml",
    "dev.yaml",
    "test.yaml",
    "prod.yaml",
    "local.yaml",
)

SECRET_TERMS = (
    "api_key",
    "apikey",
    "api-key",
    "password",
    "passwd",
    "secret_key",
    "secret-key",
    "access_token",
    "access-token",
    "private_token",
    "private-token",
    "database_password",
)


def _load_yaml(name: str) -> dict:
    path = PROFILE_DIR / name

    with path.open(
        "r",
        encoding="utf-8",
    ) as handle:
        value = yaml.safe_load(handle)

    if value is None:
        return {}

    assert isinstance(value, dict)

    return value


def _flatten_keys(
    value: object,
    prefix: str = "",
) -> list[str]:

    keys: list[str] = []

    if isinstance(value, dict):

        for key, child in value.items():

            normalized = str(key).lower()

            full_key = (
                f"{prefix}.{normalized}"
                if prefix
                else normalized
            )

            keys.append(full_key)

            keys.extend(
                _flatten_keys(
                    child,
                    full_key,
                )
            )

    elif isinstance(value, list):

        for index, child in enumerate(value):

            keys.extend(
                _flatten_keys(
                    child,
                    f"{prefix}[{index}]",
                )
            )

    return keys


def test_profile_directory_exists():
    assert PROFILE_DIR.is_dir()


@pytest.mark.parametrize(
    "profile_name",
    REQUIRED_PROFILES,
)
def test_required_profile_exists(profile_name):
    assert (PROFILE_DIR / profile_name).is_file()


@pytest.mark.parametrize(
    "profile_name",
    REQUIRED_PROFILES,
)
def test_required_profiles_are_valid_yaml(profile_name):
    loaded = _load_yaml(profile_name)
    assert isinstance(loaded, dict)


def test_defaults_profile_is_not_empty():
    defaults = _load_yaml("defaults.yaml")
    assert defaults


def test_defaults_contains_core_configuration_sections():
    defaults = _load_yaml("defaults.yaml")

    expected = {
        "runtime",
        "planner",
        "reflection",
        "learning",
        "memory",
        "logging",
        "security",
        "feature_flags",
    }

    assert expected.issubset(defaults)


def test_dev_profile_enables_development_mode():
    profile = _load_yaml("dev.yaml")

    assert (
        profile
        .get("feature_flags", {})
        .get("development_mode")
        is True
    )


def test_test_profile_uses_non_persistent_memory():
    profile = _load_yaml("test.yaml")

    assert (
        profile
        .get("memory", {})
        .get("persistence_enabled")
        is False
    )


def test_prod_profile_enables_secret_sanitization():
    profile = _load_yaml("prod.yaml")

    assert (
        profile
        .get("security", {})
        .get("sanitize_secrets")
        is True
    )


def test_local_profile_marks_local_mode():
    profile = _load_yaml("local.yaml")

    assert (
        profile
        .get("feature_flags", {})
        .get("local_mode")
        is True
    )


@pytest.mark.parametrize(
    "profile_name",
    REQUIRED_PROFILES,
)
def test_profile_contains_no_secret_configuration_keys(
    profile_name,
):
    profile = _load_yaml(profile_name)

    flattened = _flatten_keys(profile)

    violations = []

    for key in flattened:

        leaf = key.split(".")[-1]

        for term in SECRET_TERMS:

            if leaf == term:
                violations.append(key)

    assert not violations, (
        f"{profile_name} contains secret-like "
        f"configuration keys: {violations}"
    )


@pytest.mark.parametrize(
    "profile_name",
    REQUIRED_PROFILES,
)
def test_profile_contains_no_obvious_embedded_secret_values(
    profile_name,
):
    path = PROFILE_DIR / profile_name

    text = path.read_text(encoding="utf-8-sig")

    suspicious_patterns = (
        "sk-",
        "ghp_",
        "github_pat_",
        "AKIA",
        "BEGIN PRIVATE KEY",
    )

    violations = [
        pattern
        for pattern in suspicious_patterns
        if pattern in text
    ]

    assert not violations, (
        f"{profile_name} contains possible "
        f"embedded secret values: {violations}"
    )


def test_profiles_are_data_only_and_not_python_modules():
    python_files = list(
        PROFILE_DIR.glob("*.py")
    )

    assert not python_files


def test_config_package_has_no_upward_subsystem_imports():
    config_dir = ROOT / "config"

    forbidden_roots = {
        "core",
        "providers",
        "tools",
        "runtime",
        "memory",
    }

    violations = []

    for path in config_dir.rglob("*.py"):

        tree = ast.parse(
            path.read_text(encoding="utf-8-sig"),
            filename=str(path),
        )

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    root = alias.name.split(".")[0]

                    if root in forbidden_roots:

                        violations.append(
                            (
                                str(
                                    path.relative_to(ROOT)
                                ),
                                alias.name,
                            )
                        )

            elif isinstance(
                node,
                ast.ImportFrom,
            ):

                if node.module:

                    root = (
                        node.module
                        .split(".")[0]
                    )

                    if root in forbidden_roots:

                        violations.append(
                            (
                                str(
                                    path.relative_to(ROOT)
                                ),
                                node.module,
                            )
                        )

    assert not violations, (
        "Forbidden upward configuration "
        f"dependencies found: {violations}"
    )


def test_configuration_system_can_be_imported_with_profiles_present():
    from config.manager import ConfigurationSystem

    assert ConfigurationSystem is not None