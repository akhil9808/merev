"""IMP-014 Step 2F8E LLM retry configuration acceptance tests."""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

from config.schemas import ExecutionConfig


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "config" / "schemas.py"
DEFAULTS_PATH = ROOT / "config" / "profiles" / "defaults.yaml"
LLM_WRAPPER_PATH = ROOT / "core" / "llm_wrapper.py"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _tree(path: Path) -> ast.Module:
    return ast.parse(
        _read(path),
        filename=str(path),
    )


def _module_assignment_expression(
    path: Path,
    name: str,
) -> str:
    tree = _tree(path)

    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue

        for target in node.targets:
            if (
                isinstance(target, ast.Name)
                and target.id == name
            ):
                return ast.unparse(node.value)

    raise AssertionError(
        f"{name} assignment not found in {path}"
    )


def test_execution_config_preserves_existing_max_retries_default():
    config = ExecutionConfig()

    assert config.max_retries == 3


def test_execution_config_defines_retry_delay_seconds():
    config = ExecutionConfig()

    assert config.retry_delay_seconds == 1.0


def test_retry_delay_seconds_is_numeric():
    config = ExecutionConfig()

    assert isinstance(
        config.retry_delay_seconds,
        (int, float),
    )


def test_default_profile_contains_execution_mapping():
    data = yaml.safe_load(_read(DEFAULTS_PATH))

    assert isinstance(data, dict)
    assert isinstance(data.get("execution"), dict)


def test_default_profile_preserves_max_retries():
    data = yaml.safe_load(_read(DEFAULTS_PATH))

    assert data["execution"]["max_retries"] == 3


def test_default_profile_defines_retry_delay_seconds():
    data = yaml.safe_load(_read(DEFAULTS_PATH))

    assert (
        data["execution"]["retry_delay_seconds"]
        == 1.0
    )


def test_llm_wrapper_imports_canonical_get_config_gateway():
    tree = _tree(LLM_WRAPPER_PATH)

    imports = set()

    for node in tree.body:
        if (
            isinstance(node, ast.ImportFrom)
            and node.module == "config"
        ):
            imports.update(
                alias.name
                for alias in node.names
            )

    assert "get_config" in imports


def test_max_retries_public_constant_is_preserved():
    expression = _module_assignment_expression(
        LLM_WRAPPER_PATH,
        "MAX_RETRIES",
    )

    assert expression == (
        "get_config().execution.max_retries"
    )


def test_retry_delay_public_constant_is_preserved():
    expression = _module_assignment_expression(
        LLM_WRAPPER_PATH,
        "RETRY_DELAY",
    )

    assert expression == (
        "get_config().execution.retry_delay_seconds"
    )


def test_llm_wrapper_no_longer_hardcodes_max_retries():
    expression = _module_assignment_expression(
        LLM_WRAPPER_PATH,
        "MAX_RETRIES",
    )

    assert expression != "3"


def test_llm_wrapper_no_longer_hardcodes_retry_delay():
    expression = _module_assignment_expression(
        LLM_WRAPPER_PATH,
        "RETRY_DELAY",
    )

    assert expression not in {"1", "1.0"}


def test_no_llm_config_class_was_introduced():
    tree = _tree(SCHEMA_PATH)

    class_names = {
        node.name
        for node in tree.body
        if isinstance(node, ast.ClassDef)
    }

    assert "LLMConfig" not in class_names


def test_execution_config_remains_canonical_retry_owner():
    tree = _tree(SCHEMA_PATH)

    execution = next(
        node
        for node in tree.body
        if (
            isinstance(node, ast.ClassDef)
            and node.name == "ExecutionConfig"
        )
    )

    fields = {
        node.target.id
        for node in execution.body
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
        )
    }

    assert "max_retries" in fields
    assert "retry_delay_seconds" in fields


def test_core_llm_wrapper_has_no_direct_environment_access():
    source = _read(LLM_WRAPPER_PATH)

    assert "os.getenv(" not in source
    assert "os.environ[" not in source
    assert "os.environ.get(" not in source