"""
Repository Architecture Checker

Purpose
-------
Validate repository architecture rules.

Responsibilities
----------------
✓ Validate dependency rules
✓ Report architecture violations

Non Responsibilities
--------------------
✗ Scan repository
✗ Parse Python AST
✗ Build dependency graph
✗ Modify repository
"""

from __future__ import annotations


RULES = [

    (
        "core/",
        "tests",
        "Core modules must not import test modules.",
    ),

    (
        "core/",
        "archive",
        "Core modules must not import archived code.",
    ),

]


def check_architecture(
    dependency_map: dict[str, list[str]],
) -> list[dict]:

    violations = []

    for source, imports in dependency_map.items():

        source_lower = source.replace("\\", "/").lower()

        for prefix, forbidden, message in RULES:

            if not source_lower.startswith(prefix):
                continue

            for module in imports:

                module_lower = module.lower()

                parts = module_lower.replace("/", ".").split(".")

                if forbidden in parts:

                    violations.append(
                        {
                            "source": source,
                            "import": module,
                            "rule": message,
                        }
                    )

    return violations