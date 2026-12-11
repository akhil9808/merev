"""
Repository Duplicate Detector

Detects historical backup files and temporary copies.

This module never deletes or moves files.
It only reports findings.
"""

from __future__ import annotations

from pathlib import Path

from .models import (
    FileAnalysis,
    FileMetadata,
    RepositoryFile,
)

BACKUP_SUFFIXES = (
    ".backup",
    ".old",
    ".orig",
    ".tmp",
    ".temp",
    ".copy",
)

BACKUP_PATTERNS = (
    ".before_",
    ".encoding_corrupted",
    ".imp",
)


def is_duplicate(path: Path) -> bool:

    name = path.name.lower()

    if any(
        name.endswith(suffix)
        for suffix in BACKUP_SUFFIXES
    ):
        return True

    if ".before_" in name:
        return True

    if ".encoding_corrupted" in name:
        return True

    if ".imp" in name and "_backup" in name:
        return True

    return False


def detect_duplicates(
    files: list[RepositoryFile],
) -> list[RepositoryFile]:

    duplicates = []

    for file in files:

        if is_duplicate(
            file.metadata.absolute_path
        ):
            duplicates.append(file)

    return duplicates