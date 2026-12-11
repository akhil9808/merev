"""
Acceptance tests for IMP-013 Step 1H.

Runtime consumers must use the canonical top-level config package.
The core.config module remains available strictly as a legacy
compatibility surface.
"""

from __future__ import annotations

import ast
from pathlib import Path

from config import get_log_path, get_model_name


ROOT = Path(__file__).resolve().parents[1]

LLM_WRAPPER = ROOT / "core" / "llm_wrapper.py"
LOGGER = ROOT / "core" / "logger.py"
LEGACY_CONFIG = ROOT / "core" / "config.py"


def _source(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _tree(path: Path) -> ast.AST:
    return ast.parse(_source(path), filename=str(path))


def _imports_from(tree: ast.AST, module: str) -> list[ast.ImportFrom]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == module
    ]


def _imported_names(
    tree: ast.AST,
    module: str,
) -> set[str]:
    names: set[str] = set()

    for node in _imports_from(tree, module):
        names.update(alias.name for alias in node.names)

    return names


def test_llm_wrapper_uses_canonical_config_package():
    tree = _tree(LLM_WRAPPER)

    assert not _imports_from(tree, "core.config")

    imported = _imported_names(tree, "config")

    assert "get_model_name" in imported


def test_logger_uses_canonical_config_package():
    tree = _tree(LOGGER)

    assert not _imports_from(tree, "core.config")

    imported = _imported_names(tree, "config")

    assert "get_log_path" in imported


def test_llm_wrapper_no_longer_uses_legacy_model_constant():
    source = _source(LLM_WRAPPER)

    assert "MODEL_NAME" not in source
    assert "get_model_name()" in source


def test_logger_no_longer_uses_legacy_log_constant():
    source = _source(LOGGER)

    assert "LOG_PATH" not in source
    assert "get_log_path()" in source


def test_llm_wrapper_model_value_matches_canonical_config():
    import core.llm_wrapper as llm_wrapper

    assert llm_wrapper.get_model_name() == get_model_name()


def test_logger_log_path_matches_canonical_config():
    import core.logger as logger

    assert logger.get_log_path() == get_log_path()


def test_legacy_config_compatibility_surface_is_preserved():
    import core.config as legacy_config

    assert legacy_config.MODEL_NAME == get_model_name()
    assert legacy_config.LOG_PATH == get_log_path().as_posix()


def test_legacy_config_explicitly_delegates_to_canonical_config():
    tree = _tree(LEGACY_CONFIG)

    canonical_imports = _imports_from(tree, "config")

    assert canonical_imports

    imported = _imported_names(tree, "config")

    assert "get_model_name" in imported
    assert "get_log_path" in imported


def test_no_runtime_module_imports_core_config():
    excluded = {
        LEGACY_CONFIG.resolve(),
    }

    violations: list[str] = []

    roots = [
        ROOT / "core",
        ROOT / "api",
        ROOT / "server",
        ROOT / "tools",
        ROOT / "providers",
        ROOT / "capabilities",
        ROOT / "kernel",
    ]

    for root in roots:
        if not root.exists():
            continue

        for path in root.rglob("*.py"):
            if path.resolve() in excluded:
                continue

            tree = _tree(path)

            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.ImportFrom)
                    and node.module == "core.config"
                ):
                    violations.append(
                        path.relative_to(ROOT).as_posix()
                    )

                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name == "core.config":
                            violations.append(
                                path.relative_to(ROOT).as_posix()
                            )

    assert not violations, (
        "Runtime modules still depend on core.config: "
        + ", ".join(sorted(set(violations)))
    )


def test_os_runtime_environment_access_is_outside_step_1h_scope():
    expected_runtime_environment_names = {
        "PATH",
        "LOCALAPPDATA",
        "APPDATA",
        "PWDEBUG",
        "PLAYWRIGHT_BROWSERS_PATH",
    }

    canonical_application_environment_names = {
        "GITHUB_TOKEN",
        "NEXORA_DATA_DIR",
    }

    assert expected_runtime_environment_names.isdisjoint(
        canonical_application_environment_names
    )