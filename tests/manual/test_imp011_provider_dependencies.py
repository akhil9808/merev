"""
Permanent IMP-011 provider dependency acceptance tests.

These tests enforce the architectural dependency rules defined
by IMP-011 Provider Abstraction.

Provider modules must remain self-contained and context-ignorant.

Forbidden dependency roots:
- kernel
- core.kernel
- tools
- memory
- core.memory

The scan is recursive so future provider modules are covered
automatically.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(REPOSITORY_ROOT),
    )


PROVIDERS_ROOT = (
    REPOSITORY_ROOT
    / "providers"
)


FORBIDDEN_IMPORT_ROOTS = (
    "kernel",
    "core.kernel",
    "tools",
    "memory",
    "core.memory",
)


def provider_python_files():
    return tuple(
        sorted(
            PROVIDERS_ROOT.rglob(
                "*.py"
            )
        )
    )


def parse_provider_module(
    path: Path,
):
    source = path.read_text(
        encoding="utf-8-sig"
    )

    return ast.parse(
        source,
        filename=str(path),
    )


def imported_modules(
    tree,
):
    imports = []

    for node in ast.walk(
        tree
    ):

        if isinstance(
            node,
            ast.Import,
        ):

            for alias in node.names:

                imports.append(
                    (
                        node.lineno,
                        alias.name,
                    )
                )

        elif isinstance(
            node,
            ast.ImportFrom,
        ):

            if node.module:

                imports.append(
                    (
                        node.lineno,
                        node.module,
                    )
                )

    return tuple(
        imports
    )


def is_forbidden_import(
    module_name: str,
):
    normalized = (
        module_name
        .lstrip(".")
    )

    for root in (
        FORBIDDEN_IMPORT_ROOTS
    ):

        if (
            normalized == root
            or normalized.startswith(
                root + "."
            )
        ):
            return True

    return False


def test_provider_package_exists():
    assert PROVIDERS_ROOT.is_dir(), (
        "Canonical providers package "
        "does not exist."
    )


def test_provider_package_contains_python_modules():
    files = provider_python_files()

    assert files, (
        "No Python provider modules found."
    )


def test_all_provider_modules_parse_with_ast():
    files = provider_python_files()

    failures = []

    for path in files:

        try:

            parse_provider_module(
                path
            )

        except SyntaxError as exc:

            failures.append(
                (
                    path,
                    exc,
                )
            )

    assert not failures, (
        "Provider modules failed AST parsing: "
        + "; ".join(
            (
                f"{path.relative_to(REPOSITORY_ROOT)}"
                f": {exc}"
            )
            for path, exc
            in failures
        )
    )


def test_provider_modules_have_no_forbidden_imports():
    violations = []

    for path in (
        provider_python_files()
    ):

        tree = parse_provider_module(
            path
        )

        for (
            line_number,
            module_name,
        ) in imported_modules(
            tree
        ):

            if is_forbidden_import(
                module_name
            ):

                violations.append(
                    (
                        path,
                        line_number,
                        module_name,
                    )
                )

    assert not violations, (
        "Forbidden provider dependencies found:\n"
        + "\n".join(
            (
                f"{path.relative_to(REPOSITORY_ROOT)}"
                f":{line_number}: "
                f"{module_name}"
            )
            for (
                path,
                line_number,
                module_name,
            )
            in violations
        )
    )


def test_current_provider_dependency_surface():
    """
    Guard the known canonical provider package.

    This does not restrict future provider modules.
    It verifies that the canonical provider abstraction
    files remain part of the recursively scanned surface.
    """

    relative_files = {
        path.relative_to(
            REPOSITORY_ROOT
        ).as_posix()
        for path in provider_python_files()
    }

    required_files = {
        "providers/__init__.py",
        "providers/base_provider.py",
        "providers/ollama_provider.py",
    }

    missing = (
        required_files
        - relative_files
    )

    assert not missing, (
        "Canonical provider modules missing "
        "from dependency scan: "
        + ", ".join(
            sorted(
                missing
            )
        )
    )


TESTS = [
    test_provider_package_exists,
    test_provider_package_contains_python_modules,
    test_all_provider_modules_parse_with_ast,
    test_provider_modules_have_no_forbidden_imports,
    test_current_provider_dependency_surface,
]


def main():
    passed = 0

    for test in TESTS:

        test()

        passed += 1

        print(
            f"PASS: {test.__name__}"
        )

    print()

    print(
        "IMP-011 provider dependency "
        f"tests passed: "
        f"{passed}/{len(TESTS)}"
    )


if __name__ == "__main__":
    main()
