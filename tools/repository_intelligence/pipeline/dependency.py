"""
Repository Dependency Builder
"""

from pathlib import Path

from .import_parser import parse_imports


def build_dependencies(path: Path) -> list[str]:
    """
    Return imported modules.
    """

    return parse_imports(path)