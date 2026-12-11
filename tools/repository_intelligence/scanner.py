"""
Repository Scanner

Responsible ONLY for discovering repository files.
"""

from __future__ import annotations

import os

from pathlib import Path

from .config import (
    ROOT,
    IGNORE_DIRECTORY_NAMES,
    IGNORE_RELATIVE_PATHS,
)

from .filters import should_ignore


def scan_repository() -> list[Path]:
    """
    Discover repository files.
    """

    files: list[Path] = []

    for root, dirs, filenames in os.walk(ROOT):

        current = Path(root)

        relative = current.relative_to(ROOT).as_posix()

        if any(
            relative == ignored
            or relative.startswith(f"{ignored}/")
            for ignored in IGNORE_RELATIVE_PATHS
        ):
            dirs[:] = []
            continue

        dirs[:] = [

            directory

            for directory in dirs

            if directory not in IGNORE_DIRECTORY_NAMES

        ]

        for filename in filenames:

            path = current / filename

            if should_ignore(path):
                continue

            files.append(path)

    return files