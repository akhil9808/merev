"""
Repository Intelligence Filters

Contains file filtering logic only.
Directory filtering is handled by scanner.py.
"""

from pathlib import Path

from .config import (
    IGNORE_EXTENSIONS,
    IGNORE_FILES,
)


def should_ignore(path: Path) -> bool:
    """
    Returns True if a file should be ignored.
    """

    if path.name in IGNORE_FILES:
        return True

    if path.suffix.lower() in IGNORE_EXTENSIONS:
        return True

    return False