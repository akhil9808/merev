from __future__ import annotations

import ast
import importlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"
SCHEMA_INIT = SCHEMA_DIR / "__init__.py"
SCHEMA_README = SCHEMA_DIR / "README.md"


FORBIDDEN_TOP_LEVEL_IMPORT_ROOTS = {
    "api",
    "capabilities",
    "config",
    "core",
    "events",
    "goals",
    "kernel",
    "memory",
    "observation",
    "plugins",
    "providers",
    "runtime",
    "scheduler",
    "tools",
    "world_model",
}


FORBIDDEN_RUNTIME_CALLS = {
    "open",
    "exec",
    "eval",
}


FORBIDDEN_ATTRIBUTE_CALLS = {
    ("os", "getenv"),
    ("os", "putenv"),
    ("os", "system"),
}


def _production_schema_files() -> list[Path]:
    return sorted(
        path
        for path in SCHEMA_DIR.rglob("*.py")
        if "__pycache__" not in path.parts
    )


def _import_root(name: str | None) -> str | None:
    if not name:
        return None
    return name.split(".", 1)[0]


def _attribute_chain(node: ast.AST) -> tuple[str, ...]:
    parts: list[str] = []

    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value

    if isinstance(node, ast.Name):
        parts.append(node.id)

    return tuple(reversed(parts))


def test_schema_package_exists() -> None:
    assert SCHEMA_DIR.is_dir()
    assert SCHEMA_INIT.is_file()
    assert SCHEMA_README.is_file()


def test_schema_package_imports_without_runtime_bootstrap() -> None:
    module = importlib.import_module("schemas")

    assert module.__name__ == "schemas"
    assert module.__all__ == ()


def test_schema_package_declares_no_initial_canonical_contracts() -> None:
    module = importlib.import_module("schemas")

    public_names = {
        name
        for name in vars(module)
        if not name.startswith("_")
    }

    assert public_names == set()


def test_schema_modules_do_not_depend_on_nexora_subsystems() -> None:
    violations: list[str] = []

    for path in _production_schema_files():
        tree = ast.parse(
            path.read_text(encoding="utf-8"),
            filename=str(path),
        )

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = _import_root(alias.name)
                    if root in FORBIDDEN_TOP_LEVEL_IMPORT_ROOTS:
                        violations.append(
                            f"{path.relative_to(ROOT)} imports {alias.name}"
                        )

            elif isinstance(node, ast.ImportFrom):
                root = _import_root(node.module)
                if root in FORBIDDEN_TOP_LEVEL_IMPORT_ROOTS:
                    violations.append(
                        f"{path.relative_to(ROOT)} imports from {node.module}"
                    )

    assert violations == []


def test_schema_modules_do_not_read_environment_variables() -> None:
    violations: list[str] = []

    for path in _production_schema_files():
        tree = ast.parse(
            path.read_text(encoding="utf-8"),
            filename=str(path),
        )

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            chain = _attribute_chain(node.func)

            if chain in {
                ("os", "getenv"),
                ("os", "putenv"),
                ("os", "environ", "get"),
            }:
                violations.append(
                    f"{path.relative_to(ROOT)} calls {'.'.join(chain)}"
                )

    assert violations == []


def test_schema_modules_do_not_perform_obvious_runtime_io() -> None:
    violations: list[str] = []

    for path in _production_schema_files():
        tree = ast.parse(
            path.read_text(encoding="utf-8"),
            filename=str(path),
        )

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            if (
                isinstance(node.func, ast.Name)
                and node.func.id in FORBIDDEN_RUNTIME_CALLS
            ):
                violations.append(
                    f"{path.relative_to(ROOT)} calls {node.func.id}"
                )

            chain = _attribute_chain(node.func)

            if chain in FORBIDDEN_ATTRIBUTE_CALLS:
                violations.append(
                    f"{path.relative_to(ROOT)} calls {'.'.join(chain)}"
                )

    assert violations == []


def test_schema_foundation_does_not_modify_existing_contract_locations() -> None:
    assert (ROOT / "api" / "contracts.py").is_file()
    assert (ROOT / "core" / "memory" / "memory_models.py").is_file()


def test_schema_readme_documents_tier_zero_boundary() -> None:
    text = SCHEMA_README.read_text(encoding="utf-8")

    assert "Tier 0" in text
    assert "structure only" in text
    assert "must not import from Nexora" in text
    assert "Existing contracts are not automatically canonical" in text