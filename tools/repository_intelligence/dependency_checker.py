"""
Repository Dependency Checker

Purpose
-------
Analyze repository dependencies using the canonical dependency
pipeline.

Responsibilities
----------------
✓ Build dependency map
✓ Analyze Python files
✓ Return dependency information

Non Responsibilities
--------------------
✗ Parse AST directly
✗ Scan repository
✗ Detect architecture violations
✗ Generate reports
"""

from __future__ import annotations

from .pipeline.dependency import build_dependencies


def analyze_dependencies(
    files,
) -> dict[str, list[str]]:
    """
    Build a dependency map.

    Returns
    -------
    {
        "relative/path.py": [
            "os",
            "pathlib",
            ...
        ]
    }
    """

    dependency_map: dict[str, list[str]] = {}

    for file in files:

        path = file.metadata.absolute_path

        if path.suffix.lower() != ".py":
            continue

        dependency_map[
            file.metadata.relative_path
        ] = build_dependencies(path)

    return dependency_map