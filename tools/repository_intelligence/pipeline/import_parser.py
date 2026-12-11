"""
Repository Import Parser

Parses Python imports using Python's AST.
"""

import ast
from pathlib import Path


def parse_imports(path: Path) -> list[str]:
    """
    Return imported module names.

    Returns empty list for non-python files.
    """

    if path.suffix.lower() != ".py":
        return []

    try:

        source = path.read_text(
            encoding="utf-8",
            errors="ignore",
        )

        tree = ast.parse(source)

    except Exception:

        return []

    imports = []

    for node in ast.walk(tree):

        if isinstance(node, ast.Import):

            for alias in node.names:

                imports.append(alias.name)

        elif isinstance(node, ast.ImportFrom):

            if node.module:

                imports.append(node.module)

    return sorted(set(imports))